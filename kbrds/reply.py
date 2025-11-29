from aiogram.types import ReplyKeyboardMarkup, ReplyKeyboardRemove, KeyboardButton


main_markup = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Товары📦"),
            KeyboardButton(text="Корзина🛒"),
        ],
        [
            KeyboardButton(text="👨‍🚒Профиль"),
        ],
        [
            KeyboardButton(text="История покупок🕒"),
        ],
    ],
    resize_keyboard=True,
    input_field_placeholder='Выберите действие'
)

admin_menu_markup = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text="Категории🛒"),
            KeyboardButton(text="Товары🛍️")
        ],
        [
            KeyboardButton(text="Статистика📊"),
        ],
        [
            KeyboardButton(text="Промокоды🎁"),
            KeyboardButton(text="Рассылка🖐️")
        ],
        [
            KeyboardButton(text="🔧 Тех работы")
        ]
    ],
    resize_keyboard=True,
    input_field_placeholder='Выберите действие'
)

admin_panel_reply_markup = ReplyKeyboardMarkup(
    keyboard=[
        [
            KeyboardButton(text=""),
        ],
    ],
    resize_keyboard=True,
    input_field_placeholder='Выберите действие'
)
