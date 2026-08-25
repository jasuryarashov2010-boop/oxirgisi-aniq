from decimal import Decimal
from datetime import datetime, timezone
from sqlalchemy import select, update
from sqlalchemy.ext.asyncio import AsyncSession
from app.db import User, LedgerEntry, AuditLog, Setting, StarPackage, Gift, Order, Payment
from app.config import settings
from app.utils.text import money
from app.redis_client import lock, unlock

async def get_or_create_user(session: AsyncSession, tg_user) -> User:
    user = await session.get(User, tg_user.id)
    if not user:
        user = User(id=tg_user.id, username=tg_user.username, first_name=tg_user.first_name, last_name=tg_user.last_name)
        session.add(user)
    else:
        user.username, user.first_name, user.last_name = tg_user.username, tg_user.first_name, tg_user.last_name
        user.last_active_at = datetime.now(timezone.utc)
    await session.commit()
    await session.refresh(user)
    return user

async def ledger(session, user_id: int, delta: Decimal, entry_type: str, reference: str|None=None, reason: str|None=None):
    user=await session.get(User,user_id)
    before=Decimal(user.balance)
    after=before+delta
    if after < 0: raise ValueError('Insufficient balance')
    user.balance=after
    session.add(LedgerEntry(user_id=user_id, entry_type=entry_type, amount=delta, balance_before=before, balance_after=after, reference=reference, reason=reason))
    await session.commit()
    return after

async def add_audit(session, admin_id, action, target=None, details=None):
    session.add(AuditLog(admin_id=admin_id, action=action, target=target, details=details))
    await session.commit()

async def get_setting(session, key, default=None):
    item=await session.get(Setting,key)
    return item.value if item else default

async def set_setting(session, key, value):
    item=await session.get(Setting,key)
    if not item:
        session.add(Setting(key=key,value=str(value)))
    else: item.value=str(value)
    await session.commit()

async def stars_price(session):
    return Decimal(await get_setting(session,'stars_unit_price','200'))

async def dynamic_stars_price(session, qty:int):
    return Decimal(qty) * await stars_price(session)

async def create_order(session, user_id, service_type, quantity, target_username, amount, unit_price, gift_id=None, promo_discount=Decimal('0')):
    lock_key=f'create-order:{user_id}'
    if not await lock(lock_key): raise RuntimeError('operation_locked')
    try:
        code=f'ORD-{datetime.now(timezone.utc):%Y%m%d}-{datetime.now(timezone.utc).strftime("%H%M%S%f")[-6:]}'
        order=Order(order_code=code,user_id=user_id,service_type=service_type,quantity=quantity,target_username=target_username,
                    amount=Decimal(amount),unit_price=Decimal(unit_price),gift_id=gift_id,promo_discount=Decimal(promo_discount))
        session.add(order); await session.flush()
        await ledger(session,user_id,-Decimal(amount),'ORDER',order.order_code)
        await session.refresh(order)
        return order
    finally:
        await unlock(lock_key)
