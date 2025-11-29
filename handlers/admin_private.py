from typing import Union
import re

import aiogram
from aiogram import Router, types, F
from aiogram.enums import ParseMode
from aiogram.exceptions import TelegramBadRequest
from aiogram.fsm.context import FSMContext
from sqlalchemy import select, func
from sqlalchemy.orm import session

from database.models import User, Category, Product, Order, PromoCode, Settings
from database.orm_query import orm_add_object, orm_get_user, orm_get_categories, orm_get_products_by_category, \
    orm_get_all_products
from filters.chat_types import IsAdmin
from sqlalchemy.ext.asyncio import AsyncSession

from handlers.states import AddCategoryState, EditCategoryState, AddProductState, EditProductState, PromoCodeFSM, \
    BroadcastState, ExcelImportState
from kbrds.inline import get_callback_btns, get_categories_inline, get_products_inline, get_promocode_menu, \
    get_promocodes_keyboard
from kbrds.reply import admin_menu_markup
from utils.excel_utils import export_to_excel, import_from_excel

admin_router = Router()
admin_router.message.filter(IsAdmin())
admin_router.callback_query.filter(IsAdmin())


@admin_router.message(F.text == "/admin")
async def start_command(message: types.Message, session: AsyncSession, state: FSMContext):
    await state.clear()
    kbrd = admin_menu_markup
    await message.reply(f"🖐️Добро пожаловать в админ панель, {message.from_user.first_name}!", reply_markup=kbrd)


@admin_router.callback_query(F.data == "cats_menu")
@admin_router.message(F.text == "Категории🛒")
async def category_message(message_or_call: Union[types.Message, types.CallbackQuery], session: AsyncSession, state: FSMContext):
    await state.clear()

    kbrd = get_callback_btns(btns={
        "Просмотр и редактирование категорий🛒": "cat_page:1",
        "Добавление категорий➕": "cat_add_object",
    }, sizes=(1,))

    text = "Меню категорий🛒"
    if isinstance(message_or_call, types.CallbackQuery):
        await message_or_call.message.edit_text(text=text,reply_markup=kbrd)
    else:
        await message_or_call.reply(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("cat_page:"))
async def cat_show_and_edit_callback_query(call: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.clear()
    page = int(call.data.split(":")[1])

    all_categories = await orm_get_categories(session=session)
    kbrd = get_categories_inline(categories=all_categories, page=page)
    text = "Категории🛒"

    await call.message.edit_text(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "cat_add_object")
async def cat_add_object_callback_query(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    await state.set_state(AddCategoryState.name)

    text = f'''
<i>Напишите название категории</i>

<code>Компьютеры💻</code>
'''
    kbrd = get_callback_btns(btns={
        "❌Отменить добавление категории": "cats_menu",
    }, sizes=(1,))
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.message(AddCategoryState.name)
async def cat_add_object_message(message: types.Message, session: AsyncSession, state: FSMContext):
    await state.set_state(AddCategoryState.description)
    await state.update_data(name=message.text)

    text = f'''
<i>Напишите описание категории или нажмите кнопку "Пропустить⏩"</i>

<code>Компьютеры и ноутбуки, их составляющие</code>
'''
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": "skip_cat_desk",
        "❌Отменить добавление категории": "cats_menu",
    }, sizes=(1,))
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "skip_cat_desk", AddCategoryState.description)
@admin_router.message(AddCategoryState.description)
async def cat_add_object_message(message_or_call: Union[types.Message, types.CallbackQuery], session: AsyncSession, state: FSMContext):
    await state.set_state(AddCategoryState.confirmation)
    if isinstance(message_or_call, types.CallbackQuery):
        await state.update_data(description=None)
    else:
        await state.update_data(description=message_or_call.text)
    state_data = await state.get_data()

    text = f'''
Подтверждение создания категории

Название категории: {state_data["name"]}
Описание категории: {state_data["description"]}

Все верно?
'''
    kbrd = get_callback_btns(btns={
        "✅Все верно": "yescatconf",
        "❌Отменить создания категории": "cats_menu",
    }, sizes=(1,))
    if isinstance(message_or_call, types.CallbackQuery):
        await message_or_call.message.answer(text=text, reply_markup=kbrd)
    else:
        await message_or_call.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "yescatconf", AddCategoryState.confirmation)
async def yescatconf_message(call: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    state_data = await state.get_data()
    new_category = Category(name=state_data["name"], description=state_data.get("description"))

    session.add(new_category)
    await session.commit()

    text = f'''
Категория №{new_category.id} создана

Название: {new_category.name}
Описание: {new_category.description}
'''
    kbrd = get_callback_btns(btns={
        "⏪В меню категорий": "cats_menu",
    }, sizes=(1,))
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("category:"))
async def category_show(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    category_id = int(call.data.split("category:")[1])
    category = await session.get(Category, category_id)

    text = f'''
Категория №{category.id}

Название: {category.name}
Описание: {category.description}

'''
    kbrd = get_callback_btns(btns={
        "✏️Редактировать категорию": f"edit_category:{category_id}",
        "❌Удалить категорию": f"delete_category:{category_id}",
        "⏪Назад к списку": "cat_page:1",
    }, sizes=(1,))
    await call.message.edit_text(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("delete_category:"))
async def delete_category_callback(call: types.CallbackQuery, session: AsyncSession):
    category_id = int(call.data.split(":")[1])
    category = await session.get(Category, category_id)

    if not category:
        await call.answer("❌ Категория не найдена", show_alert=True)
        return

    products_count = await session.scalar(
        select(func.count()).select_from(Product).where(Product.category_id == category_id)
    )
    
    if products_count and products_count > 0:
        await call.answer(
            f"❌ Невозможно удалить категорию: в ней есть {products_count} товар(ов). Сначала удалите или переместите товары.",
            show_alert=True
        )
        return

    await session.delete(category)
    await session.commit()

    text = f"🗑 Категория №{category_id} успешно удалена!"
    kbrd = get_callback_btns(btns={
        "⏪ Назад к категориям": "cat_page:1",
    }, sizes=(1,))
    await call.message.edit_text(text=text, reply_markup=kbrd)




@admin_router.callback_query(F.data.startswith("edit_category:"))
async def edit_category_callback_query(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    category_id = int(call.data.split(":")[1])
    category = await session.get(Category, category_id)

    await state.update_data(category_id=category_id)

    text = f'''
Редактирование категории №{category.id}

<i>Текущее название:</i> <code>{category.name}</code>

<i>Введите новое название категории или нажмите "Пропустить⏩"</i>
'''
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": f"skip_edit_cat_name:{category_id}",
        "❌Отменить редактирование": f"category:{category_id}",
    }, sizes=(1,))
    await state.set_state(EditCategoryState.name)
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("skip_edit_cat_name:"), EditCategoryState.name)
async def skip_edit_cat_name_callback_query(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    category_id = int(call.data.split(":")[1])
    category = await session.get(Category, category_id)
    await state.update_data(name=category.name)
    await state.set_state(EditCategoryState.description)

    text = f'''
<i>Текущее описание:</i> <code>{category.description or "—"}</code>

Введите новое описание категории или нажмите "Пропустить⏩"
'''
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": f"skip_edit_cat_desk:{category_id}",
        "❌Отменить редактирование": f"category:{category_id}",
    }, sizes=(1,))
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.message(EditCategoryState.name)
async def edit_cat_name_message(message: types.Message, state: FSMContext):
    await state.update_data(name=message.text)
    await state.set_state(EditCategoryState.description)

    text = '''
<i>Введите новое описание категории или нажмите "Пропустить⏩"</i>

<code>Компьютеры и ноутбуки, их составляющие</code>
'''
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": f"skip_edit_cat_desk:{(await state.get_data())['category_id']}",
        "❌Отменить редактирование": f"category:{(await state.get_data())['category_id']}",
    }, sizes=(1,))
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("skip_edit_cat_desk:"), EditCategoryState.description)
async def skip_edit_cat_desk_callback_query(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    category_id = int(call.data.split(":")[1])
    category = await session.get(Category, category_id)
    await state.update_data(description=category.description)
    await show_edit_confirmation(call, state)


@admin_router.message(EditCategoryState.description)
async def edit_cat_description_message(message: types.Message, state: FSMContext):
    await state.update_data(description=message.text)
    await show_edit_confirmation(message, state)


async def show_edit_confirmation(message_or_call: Union[types.Message, types.CallbackQuery], state: FSMContext):
    state_data = await state.get_data()
    text = f'''
Подтверждение изменения категории

Название: {state_data["name"]}
Описание: {state_data["description"]}

Все верно?
'''
    kbrd = get_callback_btns(btns={
        "✅Сохранить изменения": "yes_edit_cat",
        "❌Отменить редактирование": f"category:{state_data['category_id']}",
    }, sizes=(1,))

    if isinstance(message_or_call, types.CallbackQuery):
        await message_or_call.message.answer(text=text, reply_markup=kbrd)
    else:
        await message_or_call.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "yes_edit_cat", EditCategoryState.description)
async def yes_edit_cat_callback_query(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    state_data = await state.get_data()
    category = await session.get(Category, state_data["category_id"])

    category.name = state_data["name"]
    category.description = state_data["description"]
    await session.commit()

    text = f'''
Категория №{category.id} успешно обновлена✅

Название: {category.name}
Описание: {category.description}
'''
    kbrd = get_callback_btns(btns={
        "⏪Назад к категории": f"cat_page:1",
    }, sizes=(1,))
    await call.message.answer(text=text, reply_markup=kbrd)
    await state.clear()


@admin_router.callback_query(F.data == "product_add")
async def product_add_callback_query(call: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.clear()
    await state.set_state(AddProductState.title)

    text = f'''
<i>Введите название товара</i>

<code>Например: Мышка Logitech G102</code>
'''
    kbrd = get_callback_btns(btns={
        "❌Отменить добавление товара": "products_menu",
    }, sizes=(1,))
    await call.message.edit_text(text=text, reply_markup=kbrd)


@admin_router.message(AddProductState.title)
async def product_add_title(message: types.Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(AddProductState.description)

    text = f'''
<i>Введите описание товара или нажмите "Пропустить⏩"</i>

<code>Компактная игровая мышь с RGB-подсветкой</code>
'''
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": "skip_prod_desc",
        "❌Отменить добавление товара": "products_menu",
    }, sizes=(1,))
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "skip_prod_desc", AddProductState.description)
@admin_router.message(AddProductState.description)
async def product_add_description(message_or_call: Union[types.Message, types.CallbackQuery], state: FSMContext, session:AsyncSession):
    if isinstance(message_or_call, types.CallbackQuery):
        await state.update_data(description=None)
    else:
        await state.update_data(description=message_or_call.text)
    await state.set_state(AddProductState.category)

    text = f'''
<i>Выберите категорию для товара</i>
'''
    categories = await orm_get_categories(session=session)
    btns = {cat.name: f"set_prod_cat:{cat.id}" for cat in categories}

    kbrd = get_callback_btns(btns=btns, sizes=(2,))
    if isinstance(message_or_call, types.CallbackQuery):
        await message_or_call.message.answer(text=text, reply_markup=kbrd)
    else:
        await message_or_call.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("set_prod_cat:"), AddProductState.category)
async def set_product_category(call: types.CallbackQuery, state: FSMContext):
    category_id = int(call.data.split(":")[1])
    await state.update_data(category_id=category_id)
    await state.set_state(AddProductState.photo)

    text = '''
<i>Отправьте фото товара или нажмите "Пропустить⏩"</i>
'''
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": "skip_prod_photo",
        "❌Отменить добавление товара": "products_menu",
    }, sizes=(1,))
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "skip_prod_photo", AddProductState.photo)
@admin_router.message(F.photo, AddProductState.photo)
async def product_add_photo(message_or_call: Union[types.Message, types.CallbackQuery], state: FSMContext):
    if isinstance(message_or_call, types.CallbackQuery):
        await state.update_data(photo_id=None)
        target = message_or_call.message
    else:
        photo_id = message_or_call.photo[-1].file_id
        await state.update_data(photo_id=photo_id)
        target = message_or_call

    await state.set_state(AddProductState.price)

    text = '''
<i>Введите цену товара (только число)</i>

<code>Например: 2499.99</code>
'''
    kbrd = get_callback_btns(btns={
        "❌Отменить добавление товара": "products_menu",
    }, sizes=(1,))
    await target.answer(text=text, reply_markup=kbrd)


@admin_router.message(AddProductState.price)
async def product_add_price(message: types.Message, state: FSMContext):
    try:
        price = float(message.text.replace(",", "."))
    except ValueError:
        await message.answer("<b>❌ Введите корректное число!</b>")
        return

    await state.update_data(price=price)
    await state.set_state(AddProductState.confirmation)

    state_data = await state.get_data()
    text = f'''
Подтверждение добавления товара

Название: <b>{state_data["title"]}</b>
Описание: <i>{state_data.get("description") or "—"}</i>
Цена: <b>{state_data["price"]}₴</b>
Категория ID: {state_data["category_id"]}
Фото: {"✅" if state_data.get("photo_id") else "❌"}

Все верно?
'''
    kbrd = get_callback_btns(btns={
        "✅Все верно": "yes_prod_conf",
        "❌Отменить добавление товара": "products_menu",
    }, sizes=(1,))
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "yes_prod_conf", AddProductState.confirmation)
async def yes_product_conf(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    state_data = await state.get_data()

    new_product = Product(
        title=state_data["title"],
        description=state_data.get("description"),
        category_id=state_data["category_id"],
        photo_id=state_data.get("photo_id"),
        price=state_data["price"],
    )

    session.add(new_product)
    await session.commit()

    text = f'''
✅ Товар №{new_product.id} успешно добавлен!

<b>{new_product.title}</b>
Цена: {new_product.price}₴
'''
    kbrd = get_callback_btns(btns={
        "⏪К меню товаров": "products_menu",
    }, sizes=(1,))
    await call.message.answer(text=text, reply_markup=kbrd)
    await state.clear()


@admin_router.callback_query(F.data == "products_menu")
@admin_router.message(F.text == "Товары🛍️")
async def products_menu_callback(message_or_call: Union[types.Message, types.CallbackQuery], state: FSMContext):
    await state.clear()

    text = "📦 Управление товарами"
    kbrd = get_callback_btns(btns={
        "🗂️ Товары по категориям": "prod_by_cats",
        "📋 Все товары": "all_products_page:1",
        "➕ Добавить товар": "product_add",
        "📥 Импорт из Excel": "excel_import",
        "📤 Экспорт в Excel": "excel_export",
    }, sizes=(1,))
    if isinstance(message_or_call, types.Message):
        await message_or_call.answer(text=text, reply_markup=kbrd)
    elif isinstance(message_or_call, types.CallbackQuery):
        await message_or_call.message.edit_text(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "prod_by_cats")
async def products_by_categories(call: types.CallbackQuery, session: AsyncSession):
    result = await session.execute(select(Category))
    categories = result.scalars().all()

    if not categories:
        await call.message.edit_text(
            text="❌ Категорий нет.",
            reply_markup=get_callback_btns(btns={"⏪ Назад": "products_menu"}, sizes=(1,))
        )
        return

    btns = {cat.name: f"show_cat_products_page:{cat.id}:1" for cat in categories}
    kbrd = get_callback_btns(btns=btns, sizes=(2,))
    kbrd.inline_keyboard.append([types.InlineKeyboardButton(text="⏪ Назад", callback_data="products_menu")])
    await call.message.edit_text("Выберите категорию:", reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("show_cat_products_page:"))
async def show_cat_products_page(call: types.CallbackQuery, session: AsyncSession):
    parts = call.data.split(":")
    category_id = int(parts[1])
    page = int(parts[2])

    category = await session.get(Category, category_id)
    result = await session.execute(select(Product).where(Product.category_id == category_id))
    products = result.scalars().all()

    if not products:
        await call.message.edit_text(
            text=f"❌ В категории <b>{category.name}</b> пока нет товаров.",
            reply_markup=get_callback_btns(btns={"⏪ Назад": "prod_by_cats"}, sizes=(1,))
        )
        return

    kbrd = get_products_inline(products=products, page=page, prefix=f"cat_{category_id}_")
    await call.message.edit_text(text=f"📦 Товары категории <b>{category.name}</b>:", reply_markup=kbrd)


@admin_router.callback_query(F.data.regexp(r"^cat_(\d+)_prod_page:(\d+)$"))
async def paginate_category_products(call: types.CallbackQuery, session: AsyncSession):
    match = re.match(r"^cat_(\d+)_prod_page:(\d+)$", call.data)
    category_id = int(match.group(1))
    page = int(match.group(2))

    category = await session.get(Category, category_id)
    result = await session.execute(select(Product).where(Product.category_id == category_id))
    products = result.scalars().all()

    kbrd = get_products_inline(products=products, page=page, prefix=f"cat_{category_id}_")
    await call.message.edit_text(text=f"📦 Товары категории <b>{category.name}</b>:", reply_markup=kbrd)


@admin_router.callback_query(F.data.regexp(r"^all_prod_page:(\d+)$"))
async def paginate_all_products(call: types.CallbackQuery, session: AsyncSession):
    match = re.match(r"^all_prod_page:(\d+)$", call.data)
    page = int(match.group(1))

    result = await session.execute(select(Product))
    products = result.scalars().all()

    kbrd = get_products_inline(products=products, page=page, prefix="all_")
    await call.message.edit_text(text="📋 Все товары:", reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("all_products_page:"))
async def all_products_page(call: types.CallbackQuery, session: AsyncSession):
    page = int(call.data.split(":")[1])

    result = await session.execute(select(Product))
    products = result.scalars().all()

    if not products:
        await call.message.edit_text(
            text="❌ Товаров пока нет.",
            reply_markup=get_callback_btns(btns={"⏪ Назад": "products_menu"}, sizes=(1,))
        )
        return

    text = "📋 Все товары:"

    kbrd = get_products_inline(products=products, page=page, prefix="all_")
    try:
        await call.message.edit_text(text=text, reply_markup=kbrd)
    except TelegramBadRequest:
        await call.message.answer(text=text, reply_markup=kbrd)
        await call.message.delete()


@admin_router.callback_query(F.data.startswith("product:"))
async def product_show(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    product_id = int(call.data.split("product:")[1])

    product = await session.get(Product, product_id)
    if not product:
        await call.answer("❌ Товар не найден", show_alert=True)
        return

    category = await session.get(Category, product.category_id)

    text = f"""
🛍 <b>Товар №{product.id}</b>

<b>Название:</b> {product.title}
<b>Описание:</b> {product.description or '—'}
<b>Категория:</b> {category.name if category else '—'}
<b>Цена:</b> 💰 {product.price}₽
"""

    kbrd = get_callback_btns(btns={
        "✏️ Редактировать": f"edit_product:{product_id}",
        "🗑 Удалить": f"delete_product:{product_id}",
        "⏪ Назад к товарам": "all_products_page:1",
    }, sizes=(1,))
    if product.photo_id:
        await call.message.answer_photo(
            photo=product.photo_id,
            caption=text,
            reply_markup=kbrd
        )
    else:
        await call.message.answer(
            text=text,
            reply_markup=kbrd
        )


@admin_router.callback_query(F.data.startswith("edit_product:"))
async def edit_product_callback(call: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    product_id = int(call.data.split(":")[1])
    product = await session.get(Product, product_id)

    if not product:
        await call.answer("❌ Товар не найден", show_alert=True)
        return

    await state.clear()
    await state.update_data(product_id=product_id)
    await state.set_state(EditProductState.title)

    text = f"""
<b>Редактирование товара №{product.id}</b>

Текущее название: <code>{product.title}</code>

<i>Введите новое название или оставьте прежнее, отправив то же значение.</i>
"""
    kbrd = get_callback_btns(btns={
        "❌ Отменить": f"product:{product.id}"
    })
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.message(EditProductState.title)
async def edit_product_title(message: types.Message, state: FSMContext):
    await state.update_data(title=message.text)
    await state.set_state(EditProductState.description)

    text = f"""
<i>Введите новое описание товара</i>

<i>Например:</i><code> iPhone 15 Pro Max 256GB, цвет Titan Gray</code>
"""
    kbrd = get_callback_btns(btns={
        "Пропустить⏩": "skip_edit_desc"
    })
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "skip_edit_desc", EditProductState.description)
@admin_router.message(EditProductState.description)
async def edit_product_description(message_or_call: Union[types.Message, types.CallbackQuery], state: FSMContext):
    if isinstance(message_or_call, types.CallbackQuery):
        await state.update_data(description=None)
        message = message_or_call.message
    else:
        await state.update_data(description=message_or_call.text)
        message = message_or_call

    await state.set_state(EditProductState.price)
    text = f"""
<i>Введите новую цену товара в гривнах</i>

<i>Например:</i><code> 34999</code>
"""
    await message.answer(text=text)


@admin_router.message(EditProductState.price)
async def edit_product_price(message: types.Message, state: FSMContext):
    try:
        price = float(message.text)
    except ValueError:
        await message.answer("❌ Введите корректную цену (число)")
        return

    await state.update_data(price=price)
    await state.set_state(EditProductState.confirmation)

    data = await state.get_data()
    text = f"""
<b>Подтверждение изменений:</b>

Название: {data['title']}
Описание: {data.get('description') or 'Без изменений'}
Цена: 💰 {data['price']}₽

<i>Сохранить изменения?</i>
"""
    kbrd = get_callback_btns(btns={
        "✅ Сохранить": "save_edit_product",
        "❌ Отменить": f"product:{data['product_id']}"
    })
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "save_edit_product", EditProductState.confirmation)
async def save_edit_product(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    data = await state.get_data()
    product = await session.get(Product, data['product_id'])

    if not product:
        await call.answer("❌ Товар не найден", show_alert=True)
        return

    product.title = data['title']
    if data.get('description') is not None:
        product.description = data['description']
    product.price = data['price']

    await session.commit()
    await state.clear()

    text = f"""
✅ Изменения сохранены!

<b>Товар №{product.id}</b>
Название: {product.title}
Описание: {product.description or '—'}
Цена: 💰 {product.price}₽
"""
    kbrd = get_callback_btns(btns={
        "⏪ Назад к товару": f"product:{product.id}"
    })
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data.startswith("delete_product:"))
async def delete_product_callback(call: types.CallbackQuery, session: AsyncSession):
    product_id = int(call.data.split(":")[1])
    product = await session.get(Product, product_id)

    if not product:
        await call.answer("❌ Товар не найден", show_alert=True)
        return

    await session.delete(product)
    await session.commit()

    text = f"🗑 Товар №{product_id} успешно удалён!"
    kbrd = get_callback_btns(btns={
        "⏪ Назад к товарам": "all_products_page:1"
    })
    await call.message.answer(text=text, reply_markup=kbrd)


@admin_router.message(F.text == "Статистика📊")
async def get_statistics(message: types.Message, session: AsyncSession):
    users_count = await session.scalar(select(func.count()).select_from(User))
    products_count = await session.scalar(select(func.count()).select_from(Product))
    statuses = ["paid", "approved", "collected", "sent"]
    status_names = {
        "paid": "💰 Оплачены",
        "approved": "✅ Одобрены",
        "collected": "📦 Собраны",
        "sent": "🚚 Отправлены"
    }

    status_counts = {}

    for s in statuses:
        count = await session.scalar(
            select(func.count()).select_from(Order).where(Order.status == s)
        )
        status_counts[s] = count or 0

    text = (
        "<b>📊 Статистика магазина</b>\n\n"
        f"👥 Пользователей: <b>{users_count}</b>\n"
        f"🛍️ Товаров в каталоге: <b>{products_count}</b>\n\n"
        "📦 <b>Успешные заказы по статусам:</b>\n"
        f"{status_names['paid']}: <b>{status_counts['paid']}</b>\n"
        f"{status_names['approved']}: <b>{status_counts['approved']}</b>\n"
        f"{status_names['collected']}: <b>{status_counts['collected']}</b>\n"
        f"{status_names['sent']}: <b>{status_counts['sent']}</b>\n\n"
        f"💸 Всего успешных заказов: <b>{sum(status_counts.values())}</b>"
    )

    await message.answer(text)


@admin_router.message(F.text == "Промокоды🎁")
async def promo_main(message: types.Message):
    await message.answer("🎁 Меню промокодов:", reply_markup=get_promocode_menu())


@admin_router.callback_query(F.data == "add_promocode")
async def add_promocode_start(call: types.CallbackQuery, state: FSMContext):
    await call.answer()
    await state.set_state(PromoCodeFSM.code)
    await call.message.edit_text("Введите текст промокода:")


@admin_router.message(PromoCodeFSM.code)
async def add_promocode_code(message: types.Message, state: FSMContext):
    await state.update_data(code=message.text.strip())
    await state.set_state(PromoCodeFSM.discount)
    await message.answer("Введите процент скидки (например, 10 или 25):")


@admin_router.message(PromoCodeFSM.discount)
async def add_promocode_discount(message: types.Message, state: FSMContext):
    try:
        discount = float(message.text.strip())
    except ValueError:
        return await message.answer("❌ Введите число (например: 15)")

    await state.update_data(discount=discount)
    await state.set_state(PromoCodeFSM.max_activations)
    
    text = """
Введите максимальное количество активаций для промокода.

Например:
• <code>100</code> - промокод можно использовать 100 раз
• <code>0</code> или отправьте "неограниченно" - без ограничений
"""
    kbrd = get_callback_btns(btns={
        "♾️ Неограниченно": "promo_unlimited",
        "❌ Отменить": "promo_cancel",
    }, sizes=(1,))
    await message.answer(text=text, reply_markup=kbrd)


@admin_router.callback_query(F.data == "promo_unlimited", PromoCodeFSM.max_activations)
async def promo_unlimited_handler(call: types.CallbackQuery, state: FSMContext, session: AsyncSession):
    await state.update_data(max_activations=None)
    await create_promocode(call.message, state, session)


@admin_router.callback_query(F.data == "promo_cancel", PromoCodeFSM.max_activations)
async def promo_cancel_handler(call: types.CallbackQuery, state: FSMContext):
    await state.clear()
    await call.message.edit_text("❌ Создание промокода отменено.", reply_markup=get_promocode_menu())


@admin_router.message(PromoCodeFSM.max_activations)
async def add_promocode_max_activations(message: types.Message, state: FSMContext, session: AsyncSession):
    text = message.text.strip().lower()
    
    if text in ["неограниченно", "не ограничено", "unlimited", "0"]:
        await state.update_data(max_activations=None)
    else:
        try:
            max_activations = int(text)
            if max_activations < 0:
                return await message.answer("❌ Количество активаций не может быть отрицательным. Введите число или 'неограниченно'.")
            await state.update_data(max_activations=max_activations)
        except ValueError:
            return await message.answer("❌ Введите число или 'неограниченно'.")
    
    await create_promocode(message, state, session)


async def create_promocode(message_or_call: Union[types.Message, types.CallbackQuery], state: FSMContext, session: AsyncSession):
    data = await state.get_data()
    code = data["code"]
    discount = data["discount"]
    max_activations = data.get("max_activations")

    new_promo = PromoCode(code=code, discount_percent=discount, max_activations=max_activations)
    session.add(new_promo)
    await session.commit()
    await state.clear()

    max_text = f"<b>{max_activations}</b> активаций" if max_activations else "♾️ <b>неограниченно</b>"
    text = f"✅ Промокод <b>{code}</b> на скидку <b>{discount}%</b> успешно создан!\n\nМаксимум активаций: {max_text}"
    
    if isinstance(message_or_call, types.CallbackQuery):
        await message_or_call.message.edit_text(text, reply_markup=get_promocode_menu())
    else:
        await message_or_call.answer(text, reply_markup=get_promocode_menu())


@admin_router.callback_query(F.data == "view_promocodes")
async def view_promocodes(call: types.CallbackQuery, session: AsyncSession):
    await call.answer()
    result = await session.scalars(select(PromoCode))
    promocodes = result.all()

    if not promocodes:
        return await call.message.edit_text("😔 Промокоды пока не созданы.", reply_markup=get_promocode_menu())

    await call.message.edit_text("🎁 Список промокодов:", reply_markup=get_promocodes_keyboard(promocodes))


@admin_router.callback_query(F.data.startswith("promo_"))
async def view_promocode_details(call: types.CallbackQuery, session: AsyncSession):
    promo_id = int(call.data.split("_")[1])
    promo = await session.get(PromoCode, promo_id)
    if not promo:
        return await call.answer("Промокод не найден", show_alert=True)

    max_activations_text = f"{promo.activations}/{promo.max_activations}" if promo.max_activations else f"{promo.activations} (♾️ неограниченно)"
    
    text = (
        f"<b>🎁 Промокод:</b> {promo.code}\n"
        f"<b>Скидка:</b> {promo.discount_percent}%\n"
        f"<b>Дата создания:</b> {promo.created_at.strftime('%d.%m.%Y %H:%M')}\n"
        f"<b>Активаций:</b> {max_activations_text}\n"
        f"<b>Использовали:</b> {len(promo.used_by)} пользователей"
    )
    
    if promo.max_activations is not None:
        remaining = promo.max_activations - promo.activations
        if remaining <= 0:
            text += "\n\n⚠️ <b>Лимит активаций исчерпан!</b>"
        elif remaining <= 5:
            text += f"\n\n⚠️ Осталось активаций: <b>{remaining}</b>"
    await call.message.edit_text(text, reply_markup=get_promocode_menu())


@admin_router.message(F.text == "Рассылка🖐️")
async def start_broadcast(message: types.Message, state:FSMContext):
    await state.set_state(BroadcastState.waiting_for_message)
    await message.answer("📢 Отправь сообщение (текст или медиа), которое нужно разослать всем пользователям.")


@admin_router.message(BroadcastState.waiting_for_message)
async def broadcast_message(message: types.Message, session: AsyncSession, state: FSMContext):
    users = (await session.execute(select(User))).scalars().all()
    sent = 0
    failed = 0

    for user in users:
        try:
            if message.photo:
                await message.bot.send_photo(
                    chat_id=user.user_id,
                    photo=message.photo[-1].file_id,
                    caption=message.caption or ""
                )
            elif message.video:
                await message.bot.send_video(
                    chat_id=user.user_id,
                    video=message.video.file_id,
                    caption=message.caption or ""
                )
            elif message.document:
                await message.bot.send_document(
                    chat_id=user.user_id,
                    document=message.document.file_id,
                    caption=message.caption or ""
                )
            elif message.text:
                await message.bot.send_message(chat_id=user.user_id, text=message.text)
            else:
                continue
            sent += 1
        except Exception as e:
            failed += 1
            print(e)
    await state.clear()

    await message.answer(f"✅ Рассылка завершена.\n📨 Успешно: {sent}\n⚠️ Ошибок: {failed}")


@admin_router.callback_query(F.data == "excel_export")
async def excel_export_handler(call: types.CallbackQuery, session: AsyncSession):
    await call.answer("⏳ Генерирую Excel файл...")
    
    try:
        excel_file = await export_to_excel(session)
        file_bytes = excel_file.read()
        
        from aiogram.types import BufferedInputFile
        
        await call.message.answer_document(
            document=BufferedInputFile(
                file=file_bytes,
                filename="products_export.xlsx"
            ),
            caption="✅ Экспорт завершен! Файл содержит все товары из базы данных."
        )
        
        kbrd = get_callback_btns(btns={
            "⏪ Назад к меню товаров": "products_menu",
        }, sizes=(1,))
        await call.message.answer("📤 Файл отправлен!", reply_markup=kbrd)
        
    except Exception as e:
        await call.message.answer(
            f"❌ Ошибка при экспорте: {str(e)}",
            reply_markup=get_callback_btns(btns={"⏪ Назад": "products_menu"}, sizes=(1,))
        )


@admin_router.callback_query(F.data == "excel_import")
async def excel_import_start(call: types.CallbackQuery, state: FSMContext):
    await state.set_state(ExcelImportState.waiting_for_file)
    
    text = """
📥 <b>Импорт товаров из Excel</b>

Отправьте Excel файл (.xlsx) со следующей структурой:

<b>Столбцы:</b>
1. Категория
2. Название
3. Калибр (может быть пустым)
4. Выстрелов (может быть пустым)
5. Фасовка
6. Цена

<b>Важно:</b>
• Первая строка должна содержать заголовки
• Если категории нет - она будет создана автоматически
• Для салютов: название будет дополнено (калибр*выстрелов)
• Описание формируется автоматически из калибра, выстрелов и фасовки
"""
    
    kbrd = get_callback_btns(btns={
        "❌ Отменить": "products_menu",
    }, sizes=(1,))
    
    await call.message.edit_text(text=text, reply_markup=kbrd)


@admin_router.message(ExcelImportState.waiting_for_file, F.document)
async def excel_import_file(message: types.Message, session: AsyncSession, state: FSMContext):
    document = message.document
    
    if not (document.file_name.endswith('.xlsx') or document.file_name.endswith('.xls')):
        await message.answer(
            "❌ Пожалуйста, отправьте файл Excel (.xlsx или .xls)",
            reply_markup=get_callback_btns(btns={"❌ Отменить": "products_menu"}, sizes=(1,))
        )
        return
    
    await message.answer("⏳ Обрабатываю файл...")
    
    try:
        file = await message.bot.get_file(document.file_id)
        file_content = await message.bot.download_file(file.file_path)
        file_bytes = file_content.read()
        created_products, created_categories, errors = await import_from_excel(session, file_bytes)
        text = f"""
✅ <b>Импорт завершен!</b>

📦 Создано товаров: <b>{created_products}</b>
📁 Создано категорий: <b>{created_categories}</b>
"""
        
        if errors:
            text += f"\n⚠️ <b>Ошибок:</b> {len(errors)}\n"
            if len(errors) <= 10:
                text += "\n".join([f"• {err}" for err in errors])
            else:
                text += "\n".join([f"• {err}" for err in errors[:10]])
                text += f"\n... и еще {len(errors) - 10} ошибок"
        else:
            text += "\n✨ Ошибок не обнаружено!"
        
        kbrd = get_callback_btns(btns={
            "⏪ Назад к меню товаров": "products_menu",
        }, sizes=(1,))
        
        await message.answer(text=text, reply_markup=kbrd)
        await state.clear()
        
    except Exception as e:
        await message.answer(
            f"❌ Ошибка при импорте: {str(e)}",
            reply_markup=get_callback_btns(btns={"⏪ Назад": "products_menu"}, sizes=(1,))
        )
        await state.clear()


@admin_router.message(ExcelImportState.waiting_for_file)
async def excel_import_wrong_file(message: types.Message):
    await message.answer(
        "❌ Пожалуйста, отправьте Excel файл (.xlsx или .xls)",
        reply_markup=get_callback_btns(btns={"❌ Отменить": "products_menu"}, sizes=(1,))
    )


@admin_router.message(F.text == "🔧 Тех работы")
async def maintenance_menu(message: types.Message, session: AsyncSession):
    result = await session.execute(
        select(Settings).where(Settings.key == "maintenance_mode")
    )
    maintenance_setting = result.scalar_one_or_none()
    
    is_enabled = False
    if maintenance_setting:
        is_enabled = maintenance_setting.value.lower() == "true"
    
    status_text = "🟢 <b>Включены</b>" if is_enabled else "🔴 <b>Выключены</b>"
    button_text = "🔴 Выключить тех работы" if is_enabled else "🟢 Включить тех работы"
    button_data = "maintenance_disable" if is_enabled else "maintenance_enable"
    
    text = f"""
🔧 <b>Управление техническими работами</b>

Текущий статус: {status_text}

Когда тех работы включены, все пользователи будут видеть сообщение "Ведутся технические работы" при любом взаимодействии с ботом.
"""
    
    kbrd = get_callback_btns(btns={
        button_text: button_data,
        "⏪ Назад": "admin_back",
    }, sizes=(1,))
    
    await message.answer(text=text, reply_markup=kbrd, parse_mode="HTML")


@admin_router.callback_query(F.data == "maintenance_enable")
async def enable_maintenance(call: types.CallbackQuery, session: AsyncSession):
    result = await session.execute(
        select(Settings).where(Settings.key == "maintenance_mode")
    )
    maintenance_setting = result.scalar_one_or_none()
    
    if maintenance_setting:
        maintenance_setting.value = "true"
    else:
        maintenance_setting = Settings(key="maintenance_mode", value="true")
        session.add(maintenance_setting)
    
    await session.commit()
    
    await call.message.edit_text(
        "✅ <b>Технические работы включены</b>\n\nВсе пользователи будут видеть сообщение о тех работах.",
        parse_mode="HTML",
        reply_markup=get_callback_btns(btns={
            "🔴 Выключить тех работы": "maintenance_disable",
            "⏪ Назад": "admin_back",
        }, sizes=(1,))
    )
    await call.answer("✅ Тех работы включены", show_alert=True)


@admin_router.callback_query(F.data == "maintenance_disable")
async def disable_maintenance(call: types.CallbackQuery, session: AsyncSession):
    result = await session.execute(
        select(Settings).where(Settings.key == "maintenance_mode")
    )
    maintenance_setting = result.scalar_one_or_none()
    
    if maintenance_setting:
        maintenance_setting.value = "false"
        await session.commit()
    
    await call.message.edit_text(
        "✅ <b>Технические работы выключены</b>\n\nБот работает в обычном режиме.",
        parse_mode="HTML",
        reply_markup=get_callback_btns(btns={
            "🟢 Включить тех работы": "maintenance_enable",
            "⏪ Назад": "admin_back",
        }, sizes=(1,))
    )
    await call.answer("✅ Тех работы выключены", show_alert=True)


@admin_router.callback_query(F.data == "admin_back")
async def admin_back(call: types.CallbackQuery):
    kbrd = admin_menu_markup
    await call.message.edit_text(
        f"🖐️Добро пожаловать в админ панель, {call.from_user.first_name}!",
        reply_markup=None
    )
    await call.message.answer("Админ панель", reply_markup=kbrd)