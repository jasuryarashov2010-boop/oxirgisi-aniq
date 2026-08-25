from aiogram import Router, F
from aiogram.types import CallbackQuery, Message, InlineKeyboardMarkup
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, desc
from app.config import settings
from app.db import Contest, ContestParticipant, PromoCode
from app.states import AdminContest, AdminPromo, AdminBroadcast
from app.keyboards import btn, admin_home
from app.services.core import add_audit
from app.notifications import notify_log
from datetime import datetime, timezone, timedelta
from decimal import Decimal

router=Router()

def is_admin(e): return e.from_user.id in settings.admin_id_list

@router.callback_query(F.data=='admin:contest')
async def contest_menu(call,state):
    if not is_admin(call): return await call.answer('⛔️',show_alert=True)
    await state.set_state(AdminContest.title); await call.message.edit_text('<b>🏆 Konkurs yaratish</b>\n\nNomini yuboring:',parse_mode='HTML'); await call.answer()

@router.message(AdminContest.title)
async def c1(m,state): await state.update_data(title=m.text); await state.set_state(AdminContest.description); await m.answer('📝 Tavsifini yuboring:')
@router.message(AdminContest.description)
async def c2(m,state): await state.update_data(description=m.text); await state.set_state(AdminContest.prize); await m.answer('🎁 Sovrinini yuboring:')
@router.message(AdminContest.prize)
async def c3(m,state): await state.update_data(prize=m.text); await state.set_state(AdminContest.duration_hours); await m.answer('⏱ Davomiyligi necha soat? Masalan: 24')
@router.message(AdminContest.duration_hours)
async def c4(m,state):
    try: h=int(m.text)
    except: return await m.answer('❌ Butun son kiriting.')
    await state.update_data(hours=h); await state.set_state(AdminContest.winners); await m.answer('🏆 G‘oliblar soni?')
@router.message(AdminContest.winners)
async def c5(m,state,session):
    try: w=int(m.text)
    except: return await m.answer('❌ Butun son kiriting.')
    d=await state.get_data(); c=Contest(title=d['title'],description=d['description'],prize=d['prize'],starts_at=datetime.now(timezone.utc),ends_at=datetime.now(timezone.utc)+timedelta(hours=d['hours']),winners_count=w,active=True)
    session.add(c); await session.commit(); await add_audit(session,m.from_user.id,'CONTEST_CREATE',str(c.id),d['title']); await state.clear(); await m.answer(f'✅ Konkurs yaratildi: <b>#{c.id}</b>',parse_mode='HTML',reply_markup=admin_home()); await notify_log(m.bot,f'🏆 Contest #{c.id} created by {m.from_user.id}')

@router.callback_query(F.data=='admin:promo')
async def promo_menu(call,state):
    if not is_admin(call): return await call.answer('⛔️',show_alert=True)
    await state.set_state(AdminPromo.code); await call.message.edit_text('<b>🎟 Promo yaratish</b>\n\nKodini yuboring:',parse_mode='HTML'); await call.answer()
@router.message(AdminPromo.code)
async def p1(m,state): await state.update_data(code=m.text.upper()); await state.set_state(AdminPromo.discount_type); await m.answer('Turini yuboring: <code>percent</code> yoki <code>fixed</code>',parse_mode='HTML')
@router.message(AdminPromo.discount_type)
async def p2(m,state):
    t=m.text.lower().strip()
    if t not in {'percent','fixed'}: return await m.answer('❌ percent yoki fixed')
    await state.update_data(discount_type=t); await state.set_state(AdminPromo.value); await m.answer('💰 Qiymatini yuboring:')
@router.message(AdminPromo.value)
async def p3(m,state):
    try: v=Decimal(m.text.replace(',','.'))
    except: return await m.answer('❌ Raqam kiriting.')
    await state.update_data(value=v); await state.set_state(AdminPromo.max_uses); await m.answer('🔢 Maksimal foydalanish soni?')
@router.message(AdminPromo.max_uses)
async def p4(m,state,session):
    try: mx=int(m.text)
    except: return await m.answer('❌ Butun son kiriting.')
    d=await state.get_data(); p=PromoCode(code=d['code'],discount_type=d['discount_type'],value=d['value'],max_uses=mx); session.add(p); await session.commit(); await add_audit(session,m.from_user.id,'PROMO_CREATE',p.code,f'{p.discount_type}:{p.value}'); await state.clear(); await m.answer(f'✅ Promo <code>{p.code}</code> yaratildi.',parse_mode='HTML',reply_markup=admin_home())

@router.callback_query(F.data=='admin:broadcast')
async def broadcast(call,state):
    if not is_admin(call): return await call.answer('⛔️',show_alert=True)
    await state.set_state(AdminBroadcast.text); await call.message.edit_text('<b>📢 Broadcast</b>\n\nYuboriladigan matnni yuboring:',parse_mode='HTML'); await call.answer()

@router.message(AdminBroadcast.text)
async def broadcast_send(m,state,session):
    from app.db import User
    users=(await session.execute(select(User.id).where(User.blocked==False))).scalars().all(); sent=0; fail=0
    for uid in users:
        try: await m.bot.send_message(uid,m.text,parse_mode='HTML'); sent+=1
        except: fail+=1
    await state.clear(); await m.answer(f'✅ Broadcast yakunlandi.\n\nYuborildi: <b>{sent}</b>\nXato: <b>{fail}</b>',parse_mode='HTML',reply_markup=admin_home())
