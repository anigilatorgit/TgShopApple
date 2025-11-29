import math
from aiogram.types import InlineKeyboardButton, InlineKeyboardMarkup
from aiogram.utils.keyboard import InlineKeyboardBuilder

from database.models import Category, Product


def get_callback_btns(
        *,
        btns: dict[str, str],
        sizes: tuple[int] = (3,)):
    keyboard = InlineKeyboardBuilder()

    for text, data in btns.items():
        keyboard.add(InlineKeyboardButton(text=text, callback_data=data))

    return keyboard.adjust(*sizes).as_markup()


def get_url_btns(
        *,
        btns: dict[str, str],
        sizes: tuple[int] = (3,)):
    keyboard = InlineKeyboardBuilder()

    for text, url in btns.items():
        keyboard.add(InlineKeyboardButton(text=text, url=url))

    return keyboard.adjust(*sizes).as_markup()


def get_inlineMix_btns(
        *,
        btns: dict[str, str],
        sizes: tuple[int] = (3,)):
    keyboard = InlineKeyboardBuilder()

    for text, value in btns.items():
        if '://' in value:
            keyboard.add(InlineKeyboardButton(text=text, url=value))
        else:
            keyboard.add(InlineKeyboardButton(text=text, callback_data=value))

    return keyboard.adjust(*sizes).as_markup()


def get_categories_inline(categories: list[Category], page: int = 1) -> InlineKeyboardMarkup:

    per_page = 10
    total_pages = max(1, math.ceil(len(categories) / per_page))
    page = max(1, min(page, total_pages))

    start_index = (page - 1) * per_page
    end_index = start_index + per_page
    current_categories = categories[start_index:end_index]

    keyboard = InlineKeyboardBuilder()

    for cat in current_categories:
        keyboard.add(InlineKeyboardButton(text=cat.name, callback_data=f"category:{cat.id}"))
    keyboard.adjust(2)

    nav_buttons = []
    if page > 1:
        nav_buttons.append(InlineKeyboardButton(text="⬅️", callback_data=f"cat_page:{page - 1}"))
    else:
        nav_buttons.append(InlineKeyboardButton(text=" ", callback_data="ignore"))

    nav_buttons.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="ignore"))

    if page < total_pages:
        nav_buttons.append(InlineKeyboardButton(text="➡️", callback_data=f"cat_page:{page + 1}"))
    else:
        nav_buttons.append(InlineKeyboardButton(text=" ", callback_data="ignore"))

    keyboard.row(*nav_buttons)

    # Кнопка назад
    keyboard.row(InlineKeyboardButton(text="🔙 Назад", callback_data="back"))

    return keyboard.as_markup()


def get_products_inline(products: list, page: int = 1, per_page: int = 10, prefix: str = "") -> InlineKeyboardMarkup:
    total_pages = max(1, math.ceil(len(products) / per_page))
    page = max(1, min(page, total_pages))

    start_index = (page - 1) * per_page
    end_index = start_index + per_page
    current_products = products[start_index:end_index]

    keyboard = InlineKeyboardBuilder()

    for prod in current_products:
        keyboard.add(InlineKeyboardButton(
            text=f"{prod.title} 💰{prod.price}₽",
            callback_data=f"product:{prod.id}"
        ))
    keyboard.adjust(1)

    nav_row = []
    if page > 1:
        nav_row.append(InlineKeyboardButton(text="⬅️", callback_data=f"{prefix}prod_page:{page - 1}"))
    else:
        nav_row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))

    nav_row.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="ignore"))

    if page < total_pages:
        nav_row.append(InlineKeyboardButton(text="➡️", callback_data=f"{prefix}prod_page:{page + 1}"))
    else:
        nav_row.append(InlineKeyboardButton(text=" ", callback_data="ignore"))

    keyboard.row(*nav_row)
    keyboard.row(InlineKeyboardButton(text="⏪ Назад", callback_data="products_menu"))

    return keyboard.as_markup()


def get_user_categories_keyboard(categories):
    keyboard = [
        [InlineKeyboardButton(text=c.name, callback_data=f"user_cat:{c.id}")]
        for c in categories
    ]
    return InlineKeyboardMarkup(inline_keyboard=keyboard)


def get_user_products_keyboard(category_id, page, total_pages):
    buttons = []
    pagination = []

    if page > 1:
        pagination.append(InlineKeyboardButton(text="⬅️", callback_data=f"user_page:{category_id}:{page - 1}"))

    pagination.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="noop"))

    if page < total_pages:
        pagination.append(InlineKeyboardButton(text="➡️", callback_data=f"user_page:{category_id}:{page + 1}"))
    if pagination:
        buttons.append(pagination)

    buttons.append([InlineKeyboardButton(text="🔙 Назад к категориям", callback_data="user_back_to_categories")])
    return InlineKeyboardMarkup(inline_keyboard=buttons)


def get_user_products_inline(products: list[Product], category_id: int, page: int = 1, per_page: int = 10) -> InlineKeyboardMarkup:
    builder = InlineKeyboardBuilder()

    total_pages = max(1, math.ceil(len(products) / per_page))
    page = max(1, min(page, total_pages))

    start = (page - 1) * per_page
    end = start + per_page
    current_page_products = products[start:end]

    for i in range(0, len(current_page_products), 2):
        row = []
        for prod in current_page_products[i:i + 2]:
            row.append(
                InlineKeyboardButton(
                    text=f"{prod.title} 💰{prod.price}₽",
                    callback_data=f"user_prod_view:{prod.id}"
                )
            )
        builder.row(*row)

    pagination = []
    if page > 1:
        pagination.append(
            InlineKeyboardButton(
                text="⬅️",
                callback_data=f"user_prod_page:{category_id}:{page - 1}"
            )
        )
    elif page <= 1:
        pagination.append(
            InlineKeyboardButton(
                text=" ",
                callback_data=f"ignore"
            )
        )

    pagination.append(
        InlineKeyboardButton(
            text=f"{page}/{total_pages}",
            callback_data="noop"
        )
    )

    if page < total_pages:
        pagination.append(
            InlineKeyboardButton(
                text="➡️",
                callback_data=f"user_prod_page:{category_id}:{page + 1}"
            )
        )
    else:
        pagination.append(
            InlineKeyboardButton(
                text=" ",
                callback_data=f"ignore"
            )
        )

    builder.row(*pagination)
    builder.row(InlineKeyboardButton(text="⏪ Назад к категориям", callback_data="user_cat_page:1"))

    return builder.as_markup()


CATEGORIES_PER_PAGE = 10
CATEGORIES_PER_ROW = 2


def get_user_prod_categories_keyboard(categories, page: int = 1, per_page: int = 10):
    markup = InlineKeyboardBuilder()
    total_pages = math.ceil(len(categories) / per_page)

    start = (page - 1) * per_page
    end = start + per_page
    current_categories = categories[start:end]

    # 2 категории в ряду
    row = []
    for i, category in enumerate(current_categories, start=1):
        row.append(InlineKeyboardButton(
            text=category.name,
            callback_data=f"user_cat:{category.id}"
        ))
        if i % 2 == 0:
            markup.row(*row)
            row = []
    if row:
        markup.row(*row)

    pagination = []
    if page > 1:
        pagination.append(InlineKeyboardButton(text="⬅️", callback_data=f"cat_page_{page - 1}"))
    else:
        pagination.append(InlineKeyboardButton(text=" ", callback_data=f"ignore"))
    pagination.append(InlineKeyboardButton(text=f"{page}/{total_pages}", callback_data="noop"))
    if page < total_pages:
        pagination.append(InlineKeyboardButton(text="➡️", callback_data=f"cat_page_{page + 1}"))
    else:
        pagination.append(InlineKeyboardButton(text=" ", callback_data=f"ignore"))
    markup.row(*pagination)

    return markup.as_markup()


def get_promocode_menu():
    kb = [
        [InlineKeyboardButton(text="➕ Добавить промокод", callback_data="add_promocode")],
        [InlineKeyboardButton(text="📄 Посмотреть промокоды", callback_data="view_promocodes")]
    ]
    return InlineKeyboardMarkup(inline_keyboard=kb)


def get_promocodes_keyboard(promocodes):
    kb = []
    for promo in promocodes:
        kb.append([InlineKeyboardButton(text=f"{promo.code} ({promo.discount_percent}%)", callback_data=f"promo_{promo.id}")])
    kb.append([InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_promocode_menu")])
    return InlineKeyboardMarkup(inline_keyboard=kb)

info_btn_kb = InlineKeyboardBuilder()
info_btn_kb.add(InlineKeyboardButton(text="👨‍💻Тех.Поддержка", url="https://t.me/sample"))
info_btn_kb.add(InlineKeyboardButton(text="📕Правила", callback_data="rules"))
info_btn_kb.add(InlineKeyboardButton(text="⚙️Наши проекты", url='https://t.me/sample'))
info_btn_kb.adjust(1)

