from decimal import Decimal
from datetime import datetime, timezone, timedelta
from html import escape
from aiogram import Router, F, Bot
from aiogram.filters import CommandStart
from aiogram.fsm.context import FSMContext
from aiogram.types import Message, CallbackQuery
from sqlalchemy import select, desc, func, and_
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import User, MandatoryChannel, StarPackage, Gift, Order, Payment, PromoCode, PromoUse, Contest, ContestParticipant, Referral, LedgerEntry, Ticket
from app.keyboards import *
from app.subscription import subscription_required
from app.services.core import stars_price, dynamic_stars_price, create_order, ledger, get_setting
from app.config import settings
from app.states import StarOrder, GiftOrder, TopUp, Support, Promo
from app.notifications import notify_admins, notify_log, public_feed
from app.utils.text import money, user_label

router=Router()

async def ensure_access(event, bot, session):
    ok, channels=await subscription_required(bot,session,event.from_user.id)
    if not ok:
        if isinstance(event,CallbackQuery):
            await event.message.edit_text('<b>🔒 Botdan foydalanish uchun majburiy kanallarga obuna bo‘ling.</b>\n\nBarcha kanallarga qo‘shilgach <b>✅ Obunani tekshirish</b>ni bosing.',parse_mode='HTML',reply_markup=join_kb(channels))
            await event.answer('Avval kanallarga obuna bo‘ling.',show_alert=True)
        else:
            await event.answer('<b>🔒 Majburiy obuna</b>\n\nDavom etish uchun quyidagi kanallarga obuna bo‘ling:',parse_mode='HTML',reply_markup=join_kb(channels))
        return False
    return True

async def show_home(message:Message, session, is_edit=False):
    u=await session.get(User,message.from_user.id)
    txt=(f'<b>✨ {escape(settings.bot_name)}</b>\n\n'
         f'<b>Eng tezkor va ishonchli xizmatlardan foydalaning</b> ⚡️\n\n'
         f'🆔 <b>ID:</b> <code>{u.id}</code>\n'
         f'💰 <b>Balans:</b> {money(u.balance)}\n'
         f'🎁 <b>Cashback:</b> {money(u.cashback_balance)}\n'
         f'👥 <b>Referral:</b> {u.referral_count}\n\n'
         f'<i>⭐️ Stars va 🎁 Gift buyurtmalarini qulay tarzda bering.</i>')
    kb=main_kb(u.id in settings.admin_id_list)
    if is_edit: await message.edit_text(txt,parse_mode='HTML',reply_markup=kb)
    else: await message.answer(txt,parse_mode='HTML',reply_markup=kb)

@router.message(CommandStart())
async def start(message:Message, bot:Bot, session:AsyncSession, state:FSMContext):
    await state.clear(); u=await session.get(User,message.from_user.id)
    args=message.text.split(maxsplit=1)[1] if len(message.text.split(maxsplit=1))>1 else ''
    if args.startswith('ref_'):
        try:
            ref_id=int(args[4:])
            if ref_id != message.from_user.id:
                exists=await session.execute(select(Referral).where(Referral.referred_id==message.from_user.id))
                if not exists.scalar_one_or_none():
                    ref=await session.get(User,ref_id)
                    if ref:
                        session.add(Referral(referrer_id=ref_id,referred_id=message.from_user.id,referral_type='contest'))
                        ref.referral_count += 1
                        await session.commit()
        except Exception: pass
    ok, channels=await subscription_required(bot,session,message.from_user.id)
    if not ok:
        await message.answer('<b>🔒 Xush kelibsiz!</b>\n\nBotdan foydalanish uchun majburiy kanallarga obuna bo‘ling:',parse_mode='HTML',reply_markup=join_kb(channels))
        return
    if settings.start_animation_file_id:
        try: await message.answer_animation(settings.start_animation_file_id,caption=f'<b>🎉 Xush kelibsiz!</b>\n\n{escape(settings.bot_name)}',parse_mode='HTML')
        except Exception: pass
    await show_home(message,session)

@router.callback_query(F.data=='sub:check')
async def sub_check(call:CallbackQuery,bot:Bot,session:AsyncSession):
    ok,channels=await subscription_required(bot,session,call.from_user.id)
    if not ok:
        await call.answer('❌ Hali barcha kanallarga obuna bo‘lmagansiz.',show_alert=True); return
    await call.answer('✅ Obuna tasdiqlandi!')
    await show_home(call.message,session,is_edit=True)

@router.callback_query(F.data=='menu:home')
async def home(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    await call.answer(); await state.clear(); await show_home(call.message,session,is_edit=True)

@router.callback_query(F.data=='menu:stars')
async def stars_menu(call:CallbackQuery,bot:Bot,session:AsyncSession,state:FSMContext):
    if not await ensure_access(call,bot,session): return
    packages=(await session.execute(select(StarPackage).where(StarPackage.active==True).order_by(StarPackage.quantity))).scalars().all()
    price=await stars_price(session)
    msg=(f'<b>⭐️ Qancha Stars olasiz?</b>\n\n⚡️ Tezkor xizmat\n✅ Ishonchli xizmat\n\n'
         f'<b>Min:</b> {settings.min_stars} Stars\n<b>Max:</b> cheksiz\n\n'
         f'<b>💰 1 Stars = {money(price)}</b>\n\nKerakli miqdorni tanlang:')
    if settings.stars_animation_file_id:
        try: await call.message.answer_animation(settings.stars_animation_file_id,caption=msg,parse_mode='HTML',reply_markup=stars_kb(packages))
        except Exception: await call.message.edit_text(msg,parse_mode='HTML',reply_markup=stars_kb(packages))
    else: await call.message.edit_text(msg,parse_mode='HTML',reply_markup=stars_kb(packages))
    await call.answer()

@router.callback_query(F.data.startswith('star:pack:'))
async def star_pack(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    pid=int(call.data.split(':')[-1]); p=await session.get(StarPackage,pid)
    if not p or not p.active: return await call.answer('Paket mavjud emas.',show_alert=True)
    await state.update_data(quantity=p.quantity, service='stars')
    await state.set_state(StarOrder.target)
    await call.message.edit_text(f'<b>⭐️ {p.quantity} Stars</b>\n\n🎯 Stars kimga yuboriladi?\n\nUsername-ni <b>@username</b> ko‘rinishida yuboring.',parse_mode='HTML')
    await call.answer()

@router.callback_query(F.data=='star:custom')
async def star_custom(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    await state.set_state(StarOrder.quantity)
    await call.message.edit_text(f'<b>⭐️ Stars miqdorini kiriting</b>\n\nMinimal: <b>{settings.min_stars}</b> Stars\nMasalan: <code>350</code>',parse_mode='HTML')
    await call.answer()

@router.message(StarOrder.quantity)
async def star_qty(message,state):
    try: q=int(message.text.strip())
    except: return await message.answer('❌ Faqat butun son kiriting. Masalan: <code>350</code>',parse_mode='HTML')
    if q<settings.min_stars: return await message.answer(f'❌ Minimal miqdor: {settings.min_stars} Stars')
    await state.update_data(quantity=q,service='stars'); await state.set_state(StarOrder.target)
    await message.answer(f'<b>⭐️ {q} Stars</b>\n\n🎯 Kimga yuboriladi? <b>@username</b> yuboring.',parse_mode='HTML')

@router.message(StarOrder.target)
async def star_target(message:Message,state:FSMContext,session:AsyncSession):
    target=message.text.strip()
    if not target.startswith('@') or len(target)<4: return await message.answer('❌ Username <b>@username</b> ko‘rinishida bo‘lishi kerak.',parse_mode='HTML')
    data=await state.get_data(); qty=int(data['quantity']); amount=await dynamic_stars_price(session,qty)
    await state.update_data(target=target, amount=str(amount), unit_price=str(await stars_price(session)))
    user=await session.get(User,message.from_user.id)
    txt=(f'<b>📋 BUYURTMA</b>\n\n⭐️ <b>Stars:</b> {qty}\n👤 <b>Kimga:</b> {escape(target)}\n💰 <b>Narx:</b> {money(amount)}\n💳 <b>Balans:</b> {money(user.balance)}')
    await state.set_state(StarOrder.preview); await message.answer(txt,parse_mode='HTML',reply_markup=confirm_kb('star'))

@router.callback_query(F.data=='star:confirm')
async def star_confirm(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    data=await state.get_data(); user=await session.get(User,call.from_user.id)
    amount=Decimal(data['amount'])
    if Decimal(user.balance)<amount:
        await call.message.edit_text(f'<b>❌ Hisobda yetarli mablag‘ yo‘q.</b>\n\nKerak: {money(amount)}\nBalans: {money(user.balance)}\n\n💳 Hisobni to‘ldiring.',parse_mode='HTML',reply_markup=back_menu()); await state.clear(); return
    try:
        order=await create_order(session,user.id,'stars',int(data['quantity']),data['target'],amount,Decimal(data['unit_price']))
    except RuntimeError:
        return await call.answer('⏳ Operatsiya davom etmoqda, biroz kuting.',show_alert=True)
    await state.clear()
    text=f'<b>🆕 YANGI BUYURTMA</b>\n\n🧾 <b>{order.order_code}</b>\n👤 {user_label(user)}\n⭐️ {order.quantity} Stars\n➡️ {escape(order.target_username)}\n💰 {money(order.amount)}\n\n🟡 <b>PENDING</b>'
    kb=InlineKeyboardMarkup(inline_keyboard=[[btn('🔒 Claim','admin:order:claim:'+str(order.id),'primary'),btn('✅ Bajarildi','admin:order:complete:'+str(order.id),'success')],[btn('❌ Bekor qilish','admin:order:cancel:'+str(order.id),'danger')]])
    await notify_admins(bot,text,kb); await notify_log(bot,text)
    await call.message.edit_text(f'<b>✅ Buyurtmangiz qabul qilindi!</b>\n\n🧾 <b>{order.order_code}</b>\n⭐️ {order.quantity} Stars\n👤 {escape(order.target_username)}\n💰 {money(order.amount)}\n\n🔵 <b>Admin tomonidan bajarilishi kutilmoqda.</b>',parse_mode='HTML',reply_markup=back_menu()); await call.answer('✅ Buyurtma yaratildi')

@router.callback_query(F.data=='star:cancel')
async def star_cancel(call,state): await state.clear(); await call.message.edit_text('❌ Buyurtma bekor qilindi.',parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='menu:gifts')
async def gifts(call,bot,session):
    if not await ensure_access(call,bot,session): return
    gifts=(await session.execute(select(Gift).where(Gift.active==True).order_by(Gift.stars_value))).scalars().all()
    if not gifts: return await call.message.edit_text('<b>🎁 Hozircha giftlar mavjud emas.</b>',parse_mode='HTML',reply_markup=back_menu())
    price=await stars_price(session); rows=[]
    for g in gifts:
        total=Decimal(g.stars_value)*price
        rows.append([btn(f'{g.emoji} {g.name} • {g.stars_value} ⭐️ • {money(total)}',f'gift:pick:{g.id}','success')])
    rows.append([btn('⬅️ Orqaga','menu:home','primary')])
    kb=InlineKeyboardMarkup(inline_keyboard=rows)
    text='<b>🎁 Qanday Gift olmoqchisiz?</b>\n\nNarx Stars qiymati va admin belgilagan 1 Stars narxiga ko‘ra hisoblanadi.'
    if settings.gift_animation_file_id:
        try: await call.message.answer_animation(settings.gift_animation_file_id,caption=text,parse_mode='HTML',reply_markup=kb)
        except: await call.message.edit_text(text,parse_mode='HTML',reply_markup=kb)
    else: await call.message.edit_text(text,parse_mode='HTML',reply_markup=kb)
    await call.answer()

@router.callback_query(F.data.startswith('gift:pick:'))
async def gift_pick(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    g=await session.get(Gift,int(call.data.split(':')[-1]));
    if not g or not g.active: return await call.answer('Gift mavjud emas.',show_alert=True)
    await state.update_data(gift_id=g.id,gift_name=g.name,gift_stars=g.stars_value)
    await state.set_state(GiftOrder.target)
    await call.message.edit_text(f'<b>🎁 {escape(g.name)}</b>\n\n🎯 Gift kimga yuboriladi?\n\n@username yuboring.',parse_mode='HTML'); await call.answer()

@router.message(GiftOrder.target)
async def gift_target(message,state):
    t=message.text.strip()
    if not t.startswith('@') or len(t)<4: return await message.answer('❌ Username @username ko‘rinishida bo‘lishi kerak.')
    await state.update_data(target=t); await state.set_state(GiftOrder.delivery_mode)
    await message.answer('<b>🎁 Qanday yuborilsin?</b>',parse_mode='HTML',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[btn('🕶 Anonim','gift:mode:anonymous','primary')],[btn('👤 Profil bilan','gift:mode:profile','success')],[btn('❌ Bekor qilish','gift:cancel','danger')]]))

@router.callback_query(F.data.startswith('gift:mode:'))
async def gift_mode(call,state):
    mode=call.data.split(':')[-1]; await state.update_data(delivery_mode=mode); await state.set_state(GiftOrder.comment)
    await call.message.edit_text('<b>📝 Giftga izoh yozing</b>\n\nYoki quyidagi tugmani bosib izohsiz yuboring.',parse_mode='HTML',reply_markup=InlineKeyboardMarkup(inline_keyboard=[[btn('➡️ Izohsiz yuborish','gift:nocomment','primary')],[btn('❌ Bekor qilish','gift:cancel','danger')]])); await call.answer()

@router.callback_query(F.data=='gift:nocomment')
async def gift_nocomment(call,bot,session,state):
    await state.update_data(comment=''); await gift_preview(call,bot,session,state)

@router.message(GiftOrder.comment)
async def gift_comment(message,bot,session,state):
    await state.update_data(comment=message.text[:500]); await gift_preview(message,bot,session,state)

async def gift_preview(event,bot,session,state):
    data=await state.get_data(); user=await session.get(User,event.from_user.id); price=await stars_price(session); amount=Decimal(data['gift_stars'])*price
    await state.update_data(amount=str(amount),unit_price=str(price)); await state.set_state(GiftOrder.preview)
    txt=(f'<b>📋 GIFT BUYURTMA</b>\n\n🎁 <b>Gift:</b> {escape(data["gift_name"])}\n⭐️ <b>Qiymat:</b> {data["gift_stars"]} Stars\n🎯 <b>Kimga:</b> {escape(data["target"])}\n🕶 <b>Rejim:</b> {escape(data["delivery_mode"])}\n📝 <b>Izoh:</b> {escape(data.get("comment") or "Izohsiz")}\n💰 <b>Narx:</b> {money(amount)}\n💳 <b>Balans:</b> {money(user.balance)}')
    if isinstance(event,CallbackQuery): await event.message.edit_text(txt,parse_mode='HTML',reply_markup=confirm_kb('gift')); await event.answer()
    else: await event.answer(txt,parse_mode='HTML',reply_markup=confirm_kb('gift'))

@router.callback_query(F.data=='gift:confirm')
async def gift_confirm(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    data=await state.get_data(); user=await session.get(User,call.from_user.id); amount=Decimal(data['amount'])
    if Decimal(user.balance)<amount:
        await call.message.edit_text(f'<b>❌ Mablag‘ yetarli emas.</b>\n\nKerak: {money(amount)}\nBalans: {money(user.balance)}',parse_mode='HTML',reply_markup=back_menu()); await state.clear(); return
    try: order=await create_order(session,user.id,'gift',int(data['gift_stars']),data['target'],amount,Decimal(data['unit_price']),gift_id=int(data['gift_id']))
    except RuntimeError: return await call.answer('⏳ Operatsiya davom etmoqda.',show_alert=True)
    await state.clear(); text=(f'<b>🆕 YANGI GIFT BUYURTMA</b>\n\n🧾 <b>{order.order_code}</b>\n👤 {user_label(user)}\n🎁 {escape(data["gift_name"])}\n⭐️ {order.quantity}\n➡️ {escape(order.target_username)}\n💰 {money(order.amount)}\n\n🟡 <b>PENDING</b>')
    kb=InlineKeyboardMarkup(inline_keyboard=[[btn('🔒 Claim','admin:order:claim:'+str(order.id),'primary'),btn('✅ Bajarildi','admin:order:complete:'+str(order.id),'success')],[btn('❌ Bekor qilish','admin:order:cancel:'+str(order.id),'danger')]])
    await notify_admins(bot,text,kb); await notify_log(bot,text)
    await call.message.edit_text(f'<b>✅ Gift buyurtmangiz qabul qilindi!</b>\n\n🧾 {order.order_code}\n🎁 {escape(data["gift_name"])}\n🎯 {escape(order.target_username)}\n💰 {money(order.amount)}\n\n🔵 Admin tomonidan bajarilishi kutilmoqda.',parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='gift:cancel')
async def gift_cancel(call,state): await state.clear(); await call.message.edit_text('❌ Gift buyurtmasi bekor qilindi.',parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='menu:topup')
async def topup(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    await state.set_state(TopUp.amount); await call.message.edit_text(f'<b>💳 Hisob to‘ldirish</b>\n\nMinimal: <b>{money(settings.min_topup)}</b>\nMaksimal: <b>{money(settings.max_topup)}</b>\n\nTo‘ldirmoqchi bo‘lgan summani yuboring.',parse_mode='HTML'); await call.answer()

@router.message(TopUp.amount)
async def topup_amount(message,state,session):
    try: amount=Decimal(message.text.replace(' ','').replace(',','.'))
    except: return await message.answer('❌ Summani to‘g‘ri kiriting.')
    if amount<settings.min_topup or amount>settings.max_topup: return await message.answer(f'❌ Ruxsat etilgan oraliq: {money(settings.min_topup)} — {money(settings.max_topup)}')
    card=await get_setting(session,'payment_card','Karta sozlanmagan')
    owner=await get_setting(session,'payment_owner','')
    note=await get_setting(session,'payment_note','')
    await state.update_data(amount=str(amount)); await state.set_state(TopUp.receipt)
    await message.answer(f'<b>💳 TO‘LOV MA’LUMOTLARI</b>\n\n💰 <b>Summa:</b> {money(amount)}\n💳 <b>Karta:</b> <code>{escape(card)}</code>\n👤 <b>Egasi:</b> {escape(owner)}\n📝 <b>Izoh:</b> {escape(note)}\n\n⚠️ To‘lovdan keyin chek rasmini shu chatga yuboring.\n🚫 Soxta chek qabul qilinmaydi.',parse_mode='HTML')

@router.message(TopUp.receipt,F.photo)
async def topup_receipt(message,state,session,bot):
    data=await state.get_data(); amount=Decimal(data['amount']); file_id=message.photo[-1].file_id
    code=f'PAY-{datetime.now(timezone.utc):%Y%m%d}-{datetime.now(timezone.utc).strftime("%H%M%S%f")[-6:]}'
    p=Payment(payment_code=code,user_id=message.from_user.id,amount=amount,receipt_file_id=file_id,risk_level='LOW'); session.add(p); await session.commit(); await session.refresh(p); await state.clear()
    text=f'<b>🆕 YANGI TO‘LOV</b>\n\n💳 <b>{p.payment_code}</b>\n👤 User ID: <code>{message.from_user.id}</code>\n💰 Summa: <b>{money(amount)}</b>\n🟢 Risk: LOW\n\nKutilmoqda: admin tasdig‘i.'
    kb=InlineKeyboardMarkup(inline_keyboard=[[btn('✅ To‘lovni tasdiqlash','admin:payment:approve:'+str(p.id),'success'),btn('❌ Rad etish','admin:payment:reject:'+str(p.id),'danger')]])
    await notify_admins(bot,text,kb,file_id); await notify_log(bot,text)
    await message.answer(f'<b>✅ Chek qabul qilindi.</b>\n\n💳 {p.payment_code}\n💰 {money(amount)}\n\n🔎 Admin tekshirishi kutilmoqda.',parse_mode='HTML',reply_markup=back_menu())

@router.message(TopUp.receipt)
async def topup_receipt_invalid(message,state): await message.answer('📸 Iltimos, chekni rasm sifatida yuboring.')

@router.callback_query(F.data=='menu:profile')
async def profile(call,bot,session):
    if not await ensure_access(call,bot,session): return
    u=await session.get(User,call.from_user.id); count=await session.scalar(select(func.count(Order.id)).where(Order.user_id==u.id))
    txt=(f'<b>👤 PROFILIM</b>\n\n🆔 ID: <code>{u.id}</code>\n👤 Username: {escape("@"+u.username) if u.username else "—"}\n🧑 Ism: {escape(u.first_name or "—")}\n💰 Balans: {money(u.balance)}\n🎁 Cashback: {money(u.cashback_balance)}\n👥 Referral: {u.referral_count}\n📦 Buyurtmalar: {count}\n📅 Ro‘yxatdan o‘tgan: {u.created_at:%d.%m.%Y}\n🕒 So‘nggi faollik: {u.last_active_at:%d.%m.%Y %H:%M}')
    kb=InlineKeyboardMarkup(inline_keyboard=[[btn('💰 Hisobim','profile:balance','primary'),btn('📦 Buyurtmalarim','profile:orders','primary')],[btn('🎁 Cashback','profile:cashback','primary'),btn('👥 Referral','profile:referral','primary')],[btn('⬅️ Bosh menyu','menu:home','primary')]])
    await call.message.edit_text(txt,parse_mode='HTML',reply_markup=kb); await call.answer()

@router.callback_query(F.data=='profile:balance')
async def balance(call,bot,session):
    if not await ensure_access(call,bot,session): return
    u=await session.get(User,call.from_user.id); await call.message.edit_text(f'<b>💰 HISOBIM</b>\n\nAsosiy balans: <b>{money(u.balance)}</b>\n🎁 Cashback: <b>{money(u.cashback_balance)}</b>',parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='profile:orders')
async def my_orders(call,bot,session):
    if not await ensure_access(call,bot,session): return
    orders=(await session.execute(select(Order).where(Order.user_id==call.from_user.id).order_by(desc(Order.created_at)).limit(10))).scalars().all()
    if not orders: txt='<b>📦 Buyurtmalarim</b>\n\nHozircha buyurtma yo‘q.'
    else:
        lines=['<b>📦 OXIRGI BUYURTMALAR</b>','']
        for o in orders: lines.append(f'🧾 <code>{o.order_code}</code> • {o.service_type.upper()} • {money(o.amount)} • <b>{o.status}</b>')
        txt='\n'.join(lines)
    await call.message.edit_text(txt,parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='profile:cashback')
async def cashback(call,bot,session):
    if not await ensure_access(call,bot,session): return
    u=await session.get(User,call.from_user.id); rows=(await session.execute(select(LedgerEntry).where(and_(LedgerEntry.user_id==u.id,LedgerEntry.entry_type=='CASHBACK')).order_by(desc(LedgerEntry.created_at)).limit(10))).scalars().all()
    txt=f'<b>🎁 CASHBACK</b>\n\nMavjud: <b>{money(u.cashback_balance)}</b>\n\n'+'\n'.join([f'➕ {money(x.amount)} • {x.created_at:%d.%m.%Y}' for x in rows])
    await call.message.edit_text(txt,parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='profile:referral')
async def referral(call,bot,session):
    if not await ensure_access(call,bot,session): return
    link=f'https://t.me/{settings.public_bot_username}?start=ref_{call.from_user.id}' if settings.public_bot_username else 'Bot username sozlanmagan'
    await call.message.edit_text(f'<b>👥 REFERRAL</b>\n\nTaklif qilganlaringiz: <b>{(await session.get(User,call.from_user.id)).referral_count}</b>\n\n🔗 <code>{escape(link)}</code>\n\n🎁 Referral bonusi: <b>{money(settings.referral_bonus)}</b>',parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.callback_query(F.data=='menu:promo')
async def promo_start(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    await state.set_state(Promo.code); await call.message.edit_text('<b>🎟 Promo-kod</b>\n\nPromo-kodni yuboring:',parse_mode='HTML',reply_markup=back_menu()); await call.answer()

@router.message(Promo.code)
async def promo_apply(message,state,session):
    code=message.text.strip().upper(); p=await session.scalar(select(PromoCode).where(PromoCode.code==code,PromoCode.active==True))
    if not p or p.uses>=p.max_uses: return await message.answer('❌ Promo-kod yaroqsiz yoki limiti tugagan.')
    used=await session.scalar(select(PromoUse).where(PromoUse.promo_id==p.id,PromoUse.user_id==message.from_user.id))
    if used: return await message.answer('❌ Bu promo-koddan oldin foydalangansiz.')
    await state.clear(); await message.answer(f'✅ <b>{escape(code)}</b> qabul qilindi.\nChegirma: <b>{p.value}%</b>' if p.discount_type=='percent' else f'✅ <b>{escape(code)}</b> qabul qilindi.\nChegirma: <b>{money(p.value)}</b>',parse_mode='HTML',reply_markup=back_menu())

@router.callback_query(F.data=='menu:support')
async def support(call,bot,session,state):
    if not await ensure_access(call,bot,session): return
    await state.set_state(Support.message); await call.message.edit_text('<b>💬 Adminga habar</b>\n\nMuammo yoki savolingizni yozing. Siz uchun ticket ochiladi:',parse_mode='HTML'); await call.answer()

@router.message(Support.message)
async def support_message(message,state,session,bot):
    code=f'TKT-{datetime.now(timezone.utc):%Y%m%d}-{datetime.now(timezone.utc).strftime("%H%M%S%f")[-6:]}'
    t=Ticket(ticket_code=code,user_id=message.from_user.id,subject=message.text[:255]); session.add(t); await session.commit(); await state.clear()
    text=f'<b>💬 YANGI TICKET</b>\n\n🧾 {code}\n👤 User: <code>{message.from_user.id}</code>\n\n{escape(message.text)}'
    await notify_admins(bot,text); await notify_log(bot,text); await message.answer(f'✅ Ticket yaratildi: <code>{code}</code>\nAdmin javobini kuting.',parse_mode='HTML',reply_markup=back_menu())
