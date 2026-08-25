from decimal import Decimal
from datetime import datetime, timezone, timedelta
from html import escape
from aiogram import Router, F, Bot
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery, InlineKeyboardMarkup
from sqlalchemy import select, desc, func, and_
from app.config import settings
from app.db import Order, Payment, User, StarPackage, Gift, Setting, PromoCode, Contest, ContestParticipant, AuditLog, LedgerEntry
from app.keyboards import admin_home, btn, back_menu
from app.states import AdminPrice, AdminGift, AdminCRM, AdminBroadcast, AdminPromo, AdminContest
from app.services.core import stars_price, ledger, add_audit, set_setting
from app.notifications import notify_log, public_feed
from app.receipts import make_receipt
from app.utils.text import money, user_label

router=Router()

def admin_only(call_or_message): return call_or_message.from_user.id in settings.admin_id_list

def order_actions(order_id):
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('🔒 Claim',f'admin:order:claim:{order_id}','primary'),btn('✅ Bajarildi',f'admin:order:complete:{order_id}','success')],
        [btn('❌ Bekor qilish',f'admin:order:cancel:{order_id}','danger')],
        [btn('⬅️ Buyurtmalar', 'admin:orders','primary')]
    ])

@router.callback_query(F.data=='admin:home')
async def admin_home_cb(call,session):
    if not admin_only(call): return await call.answer('⛔️ Ruxsat yo‘q.',show_alert=True)
    await call.message.edit_text('<b>🛠 ADMIN PANEL</b>\n\nBarcha muhim operatsiyalar shu yerda boshqariladi.\n\n🛡 Moliyaviy o‘zgarishlar audit logga yoziladi.',parse_mode='HTML',reply_markup=admin_home()); await call.answer()

@router.callback_query(F.data=='admin:orders')
async def admin_orders(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    orders=(await session.execute(select(Order).order_by(desc(Order.created_at)).limit(20))).scalars().all()
    rows=[]
    for o in orders: rows.append([btn(f'🧾 {o.order_code} • {o.service_type} • {money(o.amount)}',f'admin:order:view:{o.id}','primary')])
    rows.append([btn('⬅️ Admin panel','admin:home','primary')])
    await call.message.edit_text('<b>📦 BUYURTMALAR</b>\n\nSo‘nggi 20 ta buyurtma:',parse_mode='HTML',reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()

@router.callback_query(F.data.startswith('admin:order:view:'))
async def admin_order_view(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    o=await session.get(Order,int(call.data.split(':')[-1])); u=await session.get(User,o.user_id)
    txt=(f'<b>🧾 BUYURTMA {o.order_code}</b>\n\n👤 User: {user_label(u)}\n🆔 ID: <code>{u.id}</code>\n📦 Xizmat: <b>{o.service_type.upper()}</b>\n⭐️ Miqdor: <b>{o.quantity}</b>\n🎯 Target: <b>{escape(o.target_username)}</b>\n💰 Summa: <b>{money(o.amount)}</b>\n📌 Status: <b>{o.status}</b>\n👨‍💼 Assigned: <code>{o.assigned_admin_id or "—"}</code>\n📝 Izoh: {escape(o.admin_note or "—")}')
    await call.message.edit_text(txt,parse_mode='HTML',reply_markup=order_actions(o.id)); await call.answer()

@router.callback_query(F.data.startswith('admin:order:claim:'))
async def claim(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    o=await session.get(Order,int(call.data.split(':')[-1]));
    if o.status=='COMPLETED': return await call.answer('Buyurtma allaqachon bajarilgan.',show_alert=True)
    o.assigned_admin_id=call.from_user.id; o.status='PROCESSING'; await add_audit(session,call.from_user.id,'ORDER_CLAIM',o.order_code); await call.message.edit_reply_markup(reply_markup=order_actions(o.id)); await call.answer('🔒 Buyurtma sizga biriktirildi.')

@router.callback_query(F.data.startswith('admin:order:complete:'))
async def complete(call,bot,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    o=await session.get(Order,int(call.data.split(':')[-1])); u=await session.get(User,o.user_id)
    if o.status=='COMPLETED': return await call.answer('Bu order allaqachon bajarilgan.',show_alert=True)
    o.status='COMPLETED'; o.completed_at=datetime.now(timezone.utc); o.assigned_admin_id=o.assigned_admin_id or call.from_user.id
    cb=Decimal(o.amount)*Decimal(str(settings.cashback_percent))/Decimal('100'); o.cashback=cb; u.cashback_balance += cb
    session.add(LedgerEntry(user_id=u.id,entry_type='CASHBACK',amount=cb,balance_before=u.balance,balance_after=u.balance,reference=o.order_code,reason='Completed order cashback'))
    await session.commit(); await add_audit(session,call.from_user.id,'ORDER_COMPLETE',o.order_code,f'cashback={cb}')
    path=make_receipt(o,u)
    try: await bot.send_photo(u.id,open(path,'rb'),caption=f'<b>✅ BUYURTMANGIZ BAJARILDI</b>\n\n🧾 {o.order_code}\n⭐️ {o.quantity} {o.service_type.title()}\n➡️ {escape(o.target_username)}\n💰 {money(o.amount)}\n🎁 Cashback: {money(cb)}',parse_mode='HTML')
    except Exception:
        await bot.send_message(u.id,f'<b>✅ Buyurtmangiz bajarildi.</b>\n\n🧾 {o.order_code}\n💰 {money(o.amount)}',parse_mode='HTML')
    feed=f'<b>🎉 BUYURTMA BAJARILDI</b>\n\n🧾 <b>{o.order_code}</b>\n{ "⭐️" if o.service_type=="stars" else "🎁"} {o.quantity}\n➡️ {escape(o.target_username)}\n\n✅ Muvaffaqiyatli bajarildi.'
    await public_feed(bot,feed); await notify_log(bot,feed)
    await call.message.edit_text(f'<b>✅ ORDER YAKUNLANDI</b>\n\n{o.order_code}\nUserga xabar va elektron chek yuborildi.\n🎁 Cashback: {money(cb)}',parse_mode='HTML',reply_markup=back_menu()); await call.answer('✅ Bajarildi')

@router.callback_query(F.data.startswith('admin:order:cancel:'))
async def cancel_order(call,bot,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    o=await session.get(Order,int(call.data.split(':')[-1])); u=await session.get(User,o.user_id)
    if o.status in {'COMPLETED','REFUNDED','CANCELLED'}: return await call.answer('Order holati o‘zgartirib bo‘lmaydi.',show_alert=True)
    o.status='REFUNDED'; await ledger(session,u.id,Decimal(o.amount),'REFUND',o.order_code,'Admin cancelled order')
    await add_audit(session,call.from_user.id,'ORDER_REFUND',o.order_code); await bot.send_message(u.id,f'<b>💰 Buyurtma bekor qilindi.</b>\n\n🧾 {o.order_code}\n✅ {money(o.amount)} balansingizga qaytarildi.',parse_mode='HTML'); await notify_log(bot,f'💰 REFUND <b>{o.order_code}</b> → {money(o.amount)} user {u.id}'); await call.message.edit_text(f'<b>❌ BUYURTMA BEKOR QILINDI</b>\n\n{ o.order_code }\n💰 {money(o.amount)} refund qilindi.',parse_mode='HTML',reply_markup=back_menu()); await call.answer('Refund bajarildi')

@router.callback_query(F.data=='admin:payments')
async def payments(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    ps=(await session.execute(select(Payment).order_by(desc(Payment.created_at)).limit(20))).scalars().all(); rows=[]
    for p in ps: rows.append([btn(f'💳 {p.payment_code} • {money(p.amount)} • {p.status}',f'admin:payment:view:{p.id}','primary')])
    rows.append([btn('⬅️ Admin panel','admin:home','primary')]); await call.message.edit_text('<b>💳 TO‘LOVLAR</b>',parse_mode='HTML',reply_markup=InlineKeyboardMarkup(inline_keyboard=rows)); await call.answer()

@router.callback_query(F.data.startswith('admin:payment:view:'))
async def payment_view(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    p=await session.get(Payment,int(call.data.split(':')[-1])); txt=f'<b>💳 {p.payment_code}</b>\n\n👤 User: <code>{p.user_id}</code>\n💰 Summa: <b>{money(p.amount)}</b>\n📌 Status: <b>{p.status}</b>\n🛡 Risk: <b>{p.risk_level}</b>\n\nOCR: {escape(p.ocr_text or "Hozircha yo‘q")}'
    kb=InlineKeyboardMarkup(inline_keyboard=[[btn('✅ Tasdiqlash',f'admin:payment:approve:{p.id}','success'),btn('❌ Rad etish',f'admin:payment:reject:{p.id}','danger')],[btn('⬅️ To‘lovlar','admin:payments','primary')]])
    if p.receipt_file_id:
        await call.message.answer_photo(p.receipt_file_id,caption=txt,parse_mode='HTML',reply_markup=kb)
    else: await call.message.edit_text(txt,parse_mode='HTML',reply_markup=kb)
    await call.answer()

@router.callback_query(F.data.startswith('admin:payment:approve:'))
async def payment_approve(call,bot,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    p=await session.get(Payment,int(call.data.split(':')[-1]));
    if p.status!='PENDING': return await call.answer('Payment allaqachon ko‘rib chiqilgan.',show_alert=True)
    u=await session.get(User,p.user_id); await ledger(session,u.id,Decimal(p.amount),'TOPUP',p.payment_code,'Payment approved'); p.status='APPROVED'; p.reviewed_by=call.from_user.id; p.reviewed_at=datetime.now(timezone.utc); await session.commit(); await add_audit(session,call.from_user.id,'PAYMENT_APPROVE',p.payment_code); await bot.send_message(u.id,f'<b>✅ To‘lovingiz tasdiqlandi.</b>\n\n💰 +{money(p.amount)}\n💳 {p.payment_code}\n\nJoriy balans: <b>{money(u.balance)}</b>',parse_mode='HTML'); await notify_log(bot,f'✅ PAYMENT APPROVED {p.payment_code} +{money(p.amount)} user={u.id}'); await call.message.edit_caption(caption=f'<b>✅ TO‘LOV TASDIQLANDI</b>\n\n{p.payment_code}\n+{money(p.amount)}',parse_mode='HTML'); await call.answer('Tasdiqlandi')

@router.callback_query(F.data.startswith('admin:payment:reject:'))
async def payment_reject(call,bot,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    p=await session.get(Payment,int(call.data.split(':')[-1]));
    if p.status!='PENDING': return await call.answer('Allaqachon ko‘rib chiqilgan.',show_alert=True)
    p.status='REJECTED'; p.reviewed_by=call.from_user.id; p.reviewed_at=datetime.now(timezone.utc); await session.commit(); await add_audit(session,call.from_user.id,'PAYMENT_REJECT',p.payment_code); await bot.send_message(p.user_id,f'<b>❌ To‘lov rad etildi.</b>\n\n💳 {p.payment_code}\nAgar bu xato deb hisoblasangiz, support orqali murojaat qiling.',parse_mode='HTML'); await call.message.edit_caption(caption=f'<b>❌ TO‘LOV RAD ETILDI</b>\n\n{p.payment_code}',parse_mode='HTML'); await call.answer('Rad etildi')

@router.callback_query(F.data=='admin:stars')
async def admin_stars(call,state):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    await state.set_state(AdminPrice.price); await call.message.edit_text('<b>⭐️ Stars narxi</b>\n\n1 Stars uchun yangi narxni so‘mda yuboring.\nMasalan: <code>200</code>',parse_mode='HTML'); await call.answer()

@router.message(AdminPrice.price)
async def admin_price(message,state,session):
    if not admin_only(message): return
    try: price=Decimal(message.text.replace(' ','').replace(',','.'))
    except: return await message.answer('❌ Narx noto‘g‘ri.')
    if price<=0: return await message.answer('❌ Narx 0 dan katta bo‘lishi kerak.')
    old=await stars_price(session); await set_setting(session,'stars_unit_price',price); await add_audit(session,message.from_user.id,'CHANGE_STARS_PRICE','stars',f'{old}->{price}'); await state.clear(); await message.answer(f'✅ 1 Stars = <b>{money(price)}</b>',parse_mode='HTML',reply_markup=admin_home())

@router.callback_query(F.data=='admin:crm')
async def crm(call,state):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    await state.set_state(AdminCRM.search); await call.message.edit_text('<b>👥 CRM</b>\n\nUser ID yoki @username yuboring:',parse_mode='HTML'); await call.answer()

@router.message(AdminCRM.search)
async def crm_search(message,state,session):
    q=message.text.strip(); u=None
    if q.lstrip('@').isdigit(): u=await session.get(User,int(q.lstrip('@')))
    else: u=await session.scalar(select(User).where(User.username==q.lstrip('@')))
    await state.clear()
    if not u: return await message.answer('❌ User topilmadi.')
    order_count=await session.scalar(select(func.count(Order.id)).where(Order.user_id==u.id)); payment_count=await session.scalar(select(func.count(Payment.id)).where(Payment.user_id==u.id))
    txt=f'<b>👥 CRM USER</b>\n\n🆔 <code>{u.id}</code>\n👤 {escape("@"+u.username) if u.username else "—"}\n💰 Balance: {money(u.balance)}\n🎁 Cashback: {money(u.cashback_balance)}\n👥 Referral: {u.referral_count}\n📦 Orders: {order_count}\n💳 Payments: {payment_count}\n🚫 Blocked: {u.blocked}'
    await message.answer(txt,parse_mode='HTML',reply_markup=admin_home())

@router.callback_query(F.data=='admin:finance')
async def finance(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    today=datetime.now(timezone.utc).date(); start=datetime(today.year,today.month,today.day,tzinfo=timezone.utc)
    revenue=await session.scalar(select(func.coalesce(func.sum(Order.amount),0)).where(Order.created_at>=start,Order.status=='COMPLETED')) or 0
    orders=await session.scalar(select(func.count(Order.id)).where(Order.created_at>=start,Order.status=='COMPLETED')) or 0
    top=await session.scalar(select(func.coalesce(func.sum(Payment.amount),0)).where(Payment.created_at>=start,Payment.status=='APPROVED')) or 0
    txt=f'<b>📊 MOLIYA DASHBOARD — BUGUN</b>\n\n💰 Completed sales: <b>{money(revenue)}</b>\n📦 Completed orders: <b>{orders}</b>\n💳 Approved top-ups: <b>{money(top)}</b>\n🎁 Cashback xarajati: <b>{money(Decimal(revenue)*Decimal(str(settings.cashback_percent))/Decimal(100))}</b>\n\n<i>Net foyda uchun mahsulot tannarxi va tashqi xarajatlarni ham alohida kiritish tavsiya qilinadi.</i>'
    await call.message.edit_text(txt,parse_mode='HTML',reply_markup=admin_home()); await call.answer()

@router.callback_query(F.data=='admin:gifts')
async def admin_gifts(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    gifts=(await session.execute(select(Gift).order_by(Gift.stars_value))).scalars().all(); price=await stars_price(session); lines=['<b>🎁 GIFT KATALOGI</b>','']
    for g in gifts: lines.append(f'{g.emoji} <b>{escape(g.name)}</b> — {g.stars_value} ⭐️ — {money(Decimal(g.stars_value)*price)} — {"ON" if g.active else "OFF"}')
    await call.message.edit_text('\n'.join(lines),parse_mode='HTML',reply_markup=admin_home()); await call.answer()

@router.callback_query(F.data=='admin:settings')
async def admin_settings(call,session):
    if not admin_only(call): return await call.answer('⛔️',show_alert=True)
    card=await get_setting_safe(session,'payment_card','—'); owner=await get_setting_safe(session,'payment_owner','—'); note=await get_setting_safe(session,'payment_note','—')
    await call.message.edit_text(f'<b>⚙️ SOZLAMALAR</b>\n\n💳 Karta: <code>{escape(card)}</code>\n👤 Egasi: {escape(owner)}\n📝 Izoh: {escape(note)}\n\nRender Free uchun persistent faylga tayanilmaydi; cheklar Telegram file_id bilan saqlanadi.',parse_mode='HTML',reply_markup=admin_home()); await call.answer()

async def get_setting_safe(session,key,default):
    x=await session.get(Setting,key); return x.value if x else default
