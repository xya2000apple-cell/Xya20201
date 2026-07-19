import sqlite3
import random
import json
from datetime import datetime
from telegram import Update, InlineKeyboardButton, InlineKeyboardMarkup
from telegram.ext import Application, CommandHandler, CallbackQueryHandler, MessageHandler, filters, ContextTypes

# Конфигурация
TOKEN = "8674473281:AAFEwTDwCXsTYmI598lWi8PN8zlv-o_uRAM"
ADMIN_IDS = [8411878656]  # ID админов (укажите свой)

# Инициализация БД
def init_db():
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute('''CREATE TABLE IF NOT EXISTS users
                 (user_id INTEGER PRIMARY KEY, balance INTEGER, 
                  games_played INTEGER, last_bonus DATE)''')
    c.execute('''CREATE TABLE IF NOT EXISTS poker_games
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  player1 INTEGER, player2 INTEGER, 
                  pot INTEGER, cards TEXT, status TEXT)''')
    c.execute('''CREATE TABLE IF NOT EXISTS transactions
                 (id INTEGER PRIMARY KEY AUTOINCREMENT,
                  user_id INTEGER, amount INTEGER, 
                  type TEXT, timestamp DATETIME)''')
    conn.commit()
    conn.close()

# Работа с балансом
def get_balance(user_id):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("SELECT balance FROM users WHERE user_id=?", (user_id,))
    result = c.fetchone()
    if result:
        return result[0]
    else:
        c.execute("INSERT INTO users (user_id, balance, games_played) VALUES (?, 700000, 0)", (user_id,))
        conn.commit()
        conn.close()
        return 700000

def update_balance(user_id, amount):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("UPDATE users SET balance = balance + ? WHERE user_id=?", (amount, user_id))
    conn.commit()
    conn.close()

def log_transaction(user_id, amount, type):
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("INSERT INTO transactions (user_id, amount, type, timestamp) VALUES (?, ?, ?, ?)",
              (user_id, amount, type, datetime.now()))
    conn.commit()
    conn.close()

# Игры (7 штук)
GAMES = {
    '🎰 Слоты': {'min': 50000, 'max': 5000000, 'win_chance': 0.4},
    '🎲 Кости': {'min': 50000, 'max': 20000000, 'win_chance': 0.5},
    '🃏 Блэкджек': {'min': 100000, 'max': 10000000, 'win_chance': 0.45},
    '🎯 Рулетка': {'min': 50000, 'max': 15000000, 'win_chance': 0.48},
    '🏆 Кено': {'min': 100000, 'max': 5000000, 'win_chance': 0.3},
    '🎪 Видеопокер': {'min': 50000, 'max': 8000000, 'win_chance': 0.42},
    '♠️ Покер (PVP)': {'min': 200000, 'max': 20000000, 'win_chance': 0.5}
}

# Игровые функции
async def game_slots(bet):
    win = random.random() < 0.4
    multiplier = random.choice([0, 0.5, 1, 2, 5, 10])
    if win:
        return int(bet * multiplier)
    return -bet

async def game_dice(bet):
    player = random.randint(1, 6)
    bot = random.randint(1, 6)
    if player > bot:
        return bet
    elif player < bot:
        return -bet
    else:
        return 0

async def game_blackjack(bet):
    player = random.randint(15, 21)
    bot = random.randint(15, 21)
    if player > bot:
        return bet
    elif player < bot:
        return -bet
    else:
        return 0

async def game_roulette(bet):
    if random.random() < 0.48:
        return bet * random.choice([1, 2, 5])
    return -bet

async def game_keno(bet):
    hits = random.randint(0, 10)
    if hits >= 7:
        return bet * hits
    return -bet

async def game_videopoker(bet):
    if random.random() < 0.42:
        return bet * random.choice([1, 2, 3, 5])
    return -bet

GAME_FUNCTIONS = {
    '🎰 Слоты': game_slots,
    '🎲 Кости': game_dice,
    '🃏 Блэкджек': game_blackjack,
    '🎯 Рулетка': game_roulette,
    '🏆 Кено': game_keno,
    '🎪 Видеопокер': game_videopoker,
}

# Покер (PVP)
poker_games = {}  # {game_id: {'players': [], 'bets': {}, 'status': 'waiting'}}

async def start_poker(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Только админ может создавать покер-игры")
        return
    
    keyboard = [
        [InlineKeyboardButton("♠️ Создать игру", callback_data='poker_create')],
        [InlineKeyboardButton("🔁 Присоединиться", callback_data='poker_join')],
        [InlineKeyboardButton("📊 Активные игры", callback_data='poker_list')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("♠️ Покер-комната:", reply_markup=reply_markup)

async def poker_create(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    game_id = len(poker_games) + 1
    poker_games[game_id] = {
        'players': [query.from_user.id],
        'bets': {},
        'status': 'waiting',
        'pot': 0,
        'cards': {},
        'game_id': game_id
    }
    
    await query.edit_message_text(
        f"♠️ Игра #{game_id} создана!\n"
        f"Игрок: @{query.from_user.username or query.from_user.first_name}\n"
        f"Статус: Ожидание игроков\n"
        f"Для присоединения используйте /poker"
    )

async def poker_join(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    # Поиск активной игры
    for game_id, game in poker_games.items():
        if game['status'] == 'waiting' and len(game['players']) < 2:
            game['players'].append(query.from_user.id)
            game['status'] = 'active'
            game['pot'] = 200000  # Минимальная ставка
            
            # Раздача карт
            deck = list(range(52))
            random.shuffle(deck)
            game['cards'] = {
                game['players'][0]: deck[:2],
                game['players'][1]: deck[2:4]
            }
            
            await query.edit_message_text(
                f"♠️ Игра #{game_id} началась!\n"
                f"Игроки: @{query.from_user.username or query.from_user.first_name} и оппонент\n"
                f"Банк: {game['pot']} монет\n"
                f"Ваши карты: {game['cards'][query.from_user.id]}\n"
                f"Используйте /poker_bet {game_id} [сумма] для ставки"
            )
            return
    
    await query.edit_message_text("❌ Нет доступных игр")

# Админ-панель
async def admin_panel(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in ADMIN_IDS:
        await update.message.reply_text("❌ Доступ запрещен")
        return
    
    keyboard = [
        [InlineKeyboardButton("💰 Пополнить баланс", callback_data='admin_add_balance')],
        [InlineKeyboardButton("📊 Статистика", callback_data='admin_stats')],
        [InlineKeyboardButton("👥 Все игроки", callback_data='admin_users')],
        [InlineKeyboardButton("♠️ Покер PVP", callback_data='admin_poker')],
        [InlineKeyboardButton("📈 Транзакции", callback_data='admin_transactions')]
    ]
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("👑 Админ-панель:", reply_markup=reply_markup)

async def admin_add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    context.user_data['admin_action'] = 'add_balance'
    await query.edit_message_text("Введите ID пользователя и сумму через пробел:\nПример: 123456789 1000000")

async def admin_process_add_balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    if user_id not in ADMIN_IDS:
        return
    
    try:
        parts = update.message.text.split()
        target_id = int(parts[0])
        amount = int(parts[1])
        update_balance(target_id, amount)
        log_transaction(target_id, amount, 'admin_add')
        await update.message.reply_text(f"✅ Баланс пользователя {target_id} пополнен на {amount} монет")
    except:
        await update.message.reply_text("❌ Ошибка! Используйте: ID СУММА")

async def admin_stats(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    conn = sqlite3.connect('casino.db')
    c = conn.cursor()
    c.execute("SELECT COUNT(*) FROM users")
    total_users = c.fetchone()[0]
    c.execute("SELECT SUM(balance) FROM users")
    total_balance = c.fetchone()[0] or 0
    conn.close()
    
    await query.edit_message_text(
        f"📊 Статистика:\n"
        f"👥 Всего игроков: {total_users}\n"
        f"💰 Общий баланс: {total_balance} монет\n"
        f"🎮 Активных игр: {len(poker_games)}"
    )

# Команды
async def start(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    balance = get_balance(user_id)
    await update.message.reply_text(
        f"🎰 Добро пожаловать в Казино!\n"
        f"💰 Ваш баланс: {balance} монет\n"
        f"Используйте /games для списка игр\n"
        f"Минимальная ставка: 50 000, максимальная: 20 000 000"
    )

async def games(update: Update, context: ContextTypes.DEFAULT_TYPE):
    keyboard = []
    for game_name in GAMES.keys():
        keyboard.append([InlineKeyboardButton(game_name, callback_data=f'game_{game_name}')])
    
    reply_markup = InlineKeyboardMarkup(keyboard)
    await update.message.reply_text("🎮 Выберите игру:", reply_markup=reply_markup)

async def game_handler(update: Update, context: ContextTypes.DEFAULT_TYPE):
    query = update.callback_query
    await query.answer()
    
    game_name = query.data.replace('game_', '')
    user_id = query.from_user.id
    balance = get_balance(user_id)
    
    game_info = GAMES[game_name]
    context.user_data['game'] = game_name
    context.user_data['game_info'] = game_info
    
    await query.edit_message_text(
        f"🎮 {game_name}\n"
        f"💰 Ваш баланс: {balance}\n"
        f"Ставка от {game_info['min']} до {game_info['max']}\n"
        f"Введите сумму ставки:"
    )

async def process_bet(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    try:
        bet = int(update.message.text)
        game_name = context.user_data.get('game')
        game_info = context.user_data.get('game_info')
        
        if not game_name or not game_info:
            await update.message.reply_text("❌ Сначала выберите игру через /games")
            return
        
        if bet < game_info['min'] or bet > game_info['max']:
            await update.message.reply_text(f"❌ Ставка должна быть от {game_info['min']} до {game_info['max']}")
            return
        
        balance = get_balance(user_id)
        if bet > balance:
            await update.message.reply_text(f"❌ Недостаточно средств! Ваш баланс: {balance}")
            return
        
        # Обработка PVP покера отдельно
        if game_name == '♠️ Покер (PVP)':
            await update.message.reply_text("Используйте /poker для игры в покер")
            return
        
        # Запуск игры
        if game_name in GAME_FUNCTIONS:
            result = await GAME_FUNCTIONS[game_name](bet)
            update_balance(user_id, result)
            log_transaction(user_id, result, 'game')
            new_balance = get_balance(user_id)
            
            if result > 0:
                await update.message.reply_text(
                    f"🎉 Вы выиграли {result} монет!\n"
                    f"💰 Новый баланс: {new_balance}"
                )
            elif result < 0:
                await update.message.reply_text(
                    f"😢 Вы проиграли {abs(result)} монет\n"
                    f"💰 Новый баланс: {new_balance}"
                )
            else:
                await update.message.reply_text(
                    f"🤝 Ничья!\n"
                    f"💰 Баланс: {new_balance}"
                )
    
    except ValueError:
        await update.message.reply_text("❌ Введите число!")
    except Exception as e:
        await update.message.reply_text(f"❌ Ошибка: {str(e)}")

async def balance(update: Update, context: ContextTypes.DEFAULT_TYPE):
    user_id = update.effective_user.id
    balance = get_balance(user_id)
    await update.message.reply_text(f"💰 Ваш баланс: {balance} монет")

async def poker(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await start_poker(update, context)

async def admin(update: Update, context: ContextTypes.DEFAULT_TYPE):
    await admin_panel(update, context)

# Основная функция
def main():
    init_db()
    app = Application.builder().token(TOKEN).build()
    
    # Команды
    app.add_handler(CommandHandler("start", start))
    app.add_handler(CommandHandler("games", games))
    app.add_handler(CommandHandler("balance", balance))
    app.add_handler(CommandHandler("poker", poker))
    app.add_handler(CommandHandler("admin", admin))
    
    # Обработчики
    app.add_handler(CallbackQueryHandler(game_handler, pattern='^game_'))
    app.add_handler(CallbackQueryHandler(poker_create, pattern='^poker_create$'))
    app.add_handler(CallbackQueryHandler(poker_join, pattern='^poker_join$'))
    app.add_handler(CallbackQueryHandler(admin_add_balance, pattern='^admin_add_balance$'))
    app.add_handler(CallbackQueryHandler(admin_stats, pattern='^admin_stats$'))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, process_bet))
    app.add_handler(MessageHandler(filters.TEXT & ~filters.COMMAND, admin_process_add_balance))
    
    print("🤖 Бот запущен!")
    app.run_polling()

if __name__ == "__main__":
    main()
