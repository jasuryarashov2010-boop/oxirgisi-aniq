from aiogram.types import InlineKeyboardMarkup, InlineKeyboardButton

def btn(text, data=None, style='primary', url=None):
    return InlineKeyboardButton(text=text, callback_data=data, url=url, style=style)

def join_kb(channels):
    rows=[]
    for c in channels:
        rows.append([btn(f'📢 {c.title}', url=c.invite_url, style='primary')])
    rows.append([btn('✅ Obunani tekshirish', 'sub:check', 'success')])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def main_kb(is_admin=False):
    rows=[
        [btn('🏆 Konkursda ishtirok etish','menu:contest','primary')],
        [btn('⭐️ Stars olish','menu:stars','success'), btn('🎁 Gift olish','menu:gifts','success')],
        [btn('💳 Hisob to‘ldirish','menu:topup','primary'), btn('👤 Profilim','menu:profile','primary')],
        [btn('💬 Adminga habar','menu:support','primary'), btn('🎟 Promo-kod','menu:promo','primary')],
    ]
    if is_admin: rows.append([btn('🛠 Admin panel','admin:home','danger')])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def back_menu(): return InlineKeyboardMarkup(inline_keyboard=[[btn('⬅️ Bosh menyu','menu:home','primary')]])

def stars_kb(packages):
    rows=[]
    row=[]
    for p in packages:
        row.append(btn(f'⭐️ {p.quantity}', f'star:pack:{p.id}', 'success'))
        if len(row)==2: rows.append(row); row=[]
    if row: rows.append(row)
    rows.append([btn('✏️ Boshqa miqdor','star:custom','primary')])
    rows.append([btn('⬅️ Orqaga','menu:home','primary')])
    return InlineKeyboardMarkup(inline_keyboard=rows)

def confirm_kb(prefix='order'):
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('✅ Tasdiqlash', f'{prefix}:confirm','success'), btn('❌ Bekor qilish', f'{prefix}:cancel','danger')]
    ])

def admin_home():
    return InlineKeyboardMarkup(inline_keyboard=[
        [btn('📦 Buyurtmalar','admin:orders','primary'), btn('💳 To‘lovlar','admin:payments','primary')],
        [btn('👥 CRM','admin:crm','primary'), btn('⭐️ Stars narxi','admin:stars','success')],
        [btn('🎁 Gifts','admin:gifts','success'), btn('🏆 Konkurslar','admin:contest','primary')],
        [btn('🎟 Promo','admin:promo','primary'), btn('📊 Moliya','admin:finance','primary')],
        [btn('📢 Broadcast','admin:broadcast','primary'), btn('🛡 Fraud','admin:fraud','danger')],
        [btn('⚙️ Sozlamalar','admin:settings','primary')],
        [btn('⬅️ Bosh menyu','menu:home','primary')],
    ])
