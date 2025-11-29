import re
from datetime import datetime
from typing import Union

from aiogram import Router, types, F
from aiogram.fsm.context import FSMContext
from aiogram.types import InputMediaPhoto, InlineKeyboardMarkup
from sqlalchemy import select, func
from sqlalchemy.orm.attributes import flag_modified

from config import BOT_URL, ADMIN_CHAT_ID
from database.models import User, Category, Product, Cart, Order, PromoCode
from database.orm_query import orm_get_user, orm_add_object
from sqlalchemy.ext.asyncio import AsyncSession

from handlers.states import CartState, PromoFSM, ContactDataForm
from kbrds.inline import get_callback_btns, get_user_categories_keyboard, get_user_products_keyboard, \
    get_user_products_inline, get_user_prod_categories_keyboard, get_inlineMix_btns
from kbrds.reply import main_markup
from services.payment_service import create_yookassa_payment, check_payment_status

user_router = Router()


@user_router.message(F.text == "/start")
async def start_command(message: types.Message, session: AsyncSession):
    user_id = message.from_user.id
    user = await orm_get_user(user_id=user_id, session=session)
    if not user:
        user = User(user_id=user_id, username=message.from_user.username)
        await orm_add_object(obj=user, session=session)

    kbrd = main_markup
    text = f'''
🖐️Приветсвуем, {message.from_user.first_name}
'''

    photo_path = types.FSInputFile("photo/img.png")
    await message.answer_photo(
        photo=photo_path,
        caption=text,
        reply_markup=kbrd
    )


@user_router.message(F.text == "👨‍🚒Профиль")
async def profile_message(message: types.Message, session: AsyncSession, state: FSMContext):
    await state.clear()

    user_id = message.from_user.id
    user = await orm_get_user(session=session, user_id=user_id)

    profile_text = f'''
👨‍🚒<b>Профиль</b>

🆔ID: <code>{user_id}</code>
😒Юзернейм: <code>{user.username if user.username else "Скрыт"}</code>
📦Адрес для доставки: <code>{user.contact_data.get("address") or "Не задан"}</code>
📦ФИО: <code>{user.contact_data.get("full_name") or "Не задан"}</code>
📦Контактный номер телефона: <code>{user.contact_data.get("phone") or "Не задан"}</code>
'''
    profile_kbrd = get_callback_btns(btns={
        "💎Скинуть контактные данные": "del_or_put_contact_info"
    })

    await message.answer(text=profile_text, reply_markup=profile_kbrd)


@user_router.callback_query(F.data == "del_or_put_contact_info")
async def del_contact_info(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    await state.clear()
    user_id = call.from_user.id
    user = await orm_get_user(session=session, user_id=user_id)
    user.contact_data = {}
    session.add(user)
    await session.commit()
    await call.message.answer(text="👨‍🚒Контактные данные успешно удалены")


@user_router.callback_query(F.data.startswith("user_cat_page:"))
@user_router.message(F.text == "Товары📦")
async def product_command(message_or_call: Union[types.Message, types.CallbackQuery], session: AsyncSession, state):
    await state.clear()
    categories = await session.scalars(select(Category))
    categories = list(categories)
    if not categories:
        if isinstance(message_or_call, types.CallbackQuery):
            return await message_or_call.message.answer("😒Товары пока отсутствуют.")
        else:
            return await message_or_call.answer("😒Товары пока отсутствуют.")
    if isinstance(message_or_call, types.CallbackQuery):
        page = int(message_or_call.data.split(":")[-1])
        await message_or_call.message.edit_text(
            "📦 Выберите категорию:",
            reply_markup=get_user_prod_categories_keyboard(categories, page)
        )
        await message_or_call.answer()
    else:
        return await message_or_call.answer(
            "📦 Выберите категорию:",
            reply_markup=get_user_prod_categories_keyboard(categories)
        )



@user_router.callback_query(F.data.startswith("user_cat:"))
async def user_category_selected(call: types.CallbackQuery, session: AsyncSession):
    category_id = int(call.data.split(":")[1])
    products = (await session.execute(select(Product).where(Product.category_id == category_id))).scalars().all()

    if not products:
        await call.message.edit_text("В этой категории пока нет товаров 😔")
        return

    markup = get_user_products_inline(products, category_id, page=1)
    await call.message.edit_text(
        text=f"📦 Товары категории:",
        reply_markup=markup
    )

@user_router.callback_query(F.data.startswith("user_prod_page:"))
async def user_products_page(call: types.CallbackQuery, session: AsyncSession):
    _, category_id, page = call.data.split(":")
    category_id = int(category_id)
    page = int(page)

    category = await session.scalar(select(Category).where(Category.id == category_id))
    if not category:
        return await call.answer("❌ Категория не найдена", show_alert=True)

    products = (await session.execute(
        select(Product).where(Product.category_id == category_id)
    )).scalars().all()

    markup = get_user_products_inline(products=products, category_id=category_id, page=page)
    text = f"📦 Товары категории: <b>{category.name}</b>"

    try:
        await call.message.edit_text(text=text, reply_markup=markup, parse_mode="HTML")
    except Exception:
        await call.message.answer(text=text, reply_markup=markup, parse_mode="HTML")
        await call.message.delete()

    await call.answer()


async def send_products_page(message, session, category_id, page, per_page=7):
    total = await session.scalar(
        select(func.count()).select_from(Product).where(Product.category_id == category_id)
    )
    if total == 0:
        await message.edit_text("❌ В этой категории пока нет товаров.")
        return

    total_pages = max(1, (total + per_page - 1) // per_page)

    products = await session.scalars(
        select(Product)
        .where(Product.category_id == category_id)
        .offset((page - 1) * per_page)
        .limit(per_page)
    )
    products = list(products)

    text = f"📂 <b>Товары категории:</b>\n\n"
    for p in products:
        text += f"• <b>{p.title}</b> — {p.price} грн\n{p.description or ''}\n\n"

    await message.edit_text(
        text=text,
        reply_markup=get_user_products_keyboard(category_id, page, total_pages)
    )


@user_router.callback_query(F.data.startswith("user_page:"))
async def user_products_pagination(call: types.CallbackQuery, session: AsyncSession):
    _, cat_id, page = call.data.split(":")
    await send_products_page(call.message, session, int(cat_id), int(page))


@user_router.callback_query(F.data == "user_back_to_categories")
async def back_to_categories(call: types.CallbackQuery, session: AsyncSession):
    categories = await session.scalars(select(Category))
    categories = list(categories)
    await call.message.edit_text(
        "📦 Выберите категорию:",
        reply_markup=get_user_categories_keyboard(categories)
    )


@user_router.callback_query(F.data.startswith("user_prod_view:"))
async def show_product(callback: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    product_id = int(callback.data.split(":")[1])
    product = await session.get(Product, product_id)
    if not product:
        return await callback.answer("❌ Товар не найден", show_alert=True)


    kbrd = get_callback_btns(btns={
        "🛒В корзину": f"add_to_cart:{product.id}",
        "⬅️ Назад к товарам": f"user_prod_page:{product.category_id}:1"
    }, sizes=(1,))
    desc_text = f"\n\n<pre>{product.description}</pre>" if product.description else ""

    caption = f"<b>{product.title}</b>"+desc_text+f"\n\n💰 Цена: <code>{product.price}</code> руб."

    if product.photo_id:
        try:
            await callback.message.answer_photo(
                photo=product.photo_id, caption=caption, reply_markup=kbrd)
            await callback.message.delete()
        except Exception:
            await callback.message.answer(caption, reply_markup=kbrd)
            await callback.message.delete()
    else:
        await callback.message.answer(caption, reply_markup=kbrd)
        await callback.message.delete()


@user_router.callback_query(F.data.startswith("add_to_cart:"))
async def add_to_cart(call: types.CallbackQuery, session: AsyncSession):
    product_id = int(call.data.split(":")[-1])
    user_id = call.from_user.id

    product = await session.scalar(select(Product).where(Product.id == product_id))
    if not product:
        return await call.answer("❌ Товар не найден", show_alert=True)

    cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
    if not cart:
        cart = Cart(user_id=user_id, products={})
        session.add(cart)
        await session.commit()

    products = dict(cart.products or {})
    product_key = str(product_id)

    if product_key in products:
        products[product_key]["quantity"] += 1
    else:
        products[product_key] = {"quantity": 1, "price": product.price}

    cart.products = products
    flag_modified(cart, "products")  # <<< ВАЖНО! уведомляем ORM, что поле JSON изменилось
    await session.commit()

    await call.answer(f"🛒 {product.title} добавлен в корзину (+1)", show_alert=False)


async def render_cart(cart: Cart, session: AsyncSession) -> tuple[str, InlineKeyboardMarkup]:
    """Формирует текст и клавиатуру для корзины"""
    text_lines = ["<b>🛒 Ваша корзина:</b>\n"]
    total_sum = 0

    for product_id, data in cart.products.items():
        product = await session.scalar(select(Product).where(Product.id == int(product_id)))
        if not product:
            continue

        quantity = data.get("quantity", 0)
        price = data.get("price", 0.0)
        subtotal = quantity * price
        total_sum += subtotal

        text_lines.append(
            f"<pre>• <b>{product.title} [<code>{product.id}</code>]</b>\n"
            f"   <b>Количество</b>: {quantity}\n"
            f"   <b>Цена за шт.</b>: {price:.2f} руб.\n"
            f"   <b>Сумма</b>: {subtotal:.2f} руб.</pre>\n"
        )

    promo_text = ""
    final_total = total_sum

    if cart.promo_id:
        promo = await session.get(PromoCode, cart.promo_id)
        if promo:
            discount = promo.discount_percent
            discounted = total_sum * (1 - discount / 100)
            promo_text = (
                f"\n🎟 Промокод <b>{promo.code}</b> — скидка <code>{discount:.0f}%</code>"
                f"\n<b>Итого со скидкой:</b> <code>{discounted:.2f}</code> руб."
            )
            final_total = discounted
        btns = {
            "✅ Перейти к покупке": "proceed_to_checkout",
            "🗑 Убрать товар": "remove_from_cart",
            "🗑 Очистить корзину": "clear_cart"
        }
    else:
        btns = {
            "➗Добавить промокод": "use_promo",
            "✅ Перейти к покупке": "proceed_to_checkout",
            "🗑 Убрать товар": "remove_from_cart",
            "🗑 Очистить корзину": "clear_cart"
        }

    text_lines.append(f"\n<b>Итого:</b> <code>{total_sum:.2f}</code> руб.{promo_text}")
    kbrd = get_callback_btns(btns=btns, sizes=(1,))
    
    return "\n".join(text_lines), kbrd


@user_router.message(F.text == "Корзина🛒")
async def view_cart(message: types.Message, session: AsyncSession):
    cart = await session.scalar(select(Cart).where(Cart.user_id == message.from_user.id))

    if not cart or not cart.products:
        return await message.answer("🛒 Ваша корзина пуста.")

    text, kbrd = await render_cart(cart, session)
    await message.answer(text, reply_markup=kbrd, parse_mode="HTML")


@user_router.callback_query(F.data == "use_promo")
async def ask_promo_code(call: types.CallbackQuery, state: FSMContext):
    await call.message.answer("🔤 Введите промокод:")
    await state.set_state(PromoFSM.waiting_for_code)
    await call.answer()


@user_router.message(PromoFSM.waiting_for_code)
async def process_promo_code(message: types.Message, state: FSMContext, session: AsyncSession):
    code_text = message.text.strip().upper()
    user_id = message.from_user.id

    promo = await session.scalar(select(PromoCode).where(PromoCode.code == code_text))
    if not promo:
        return await message.answer("❌ Промокод не найден.")

    if user_id in (promo.used_by or []):
        return await message.answer("⚠️ Вы уже использовали этот промокод.")
    
    if promo.max_activations is not None and promo.activations >= promo.max_activations:
        return await message.answer(f"❌ Промокод исчерпал лимит активаций ({promo.max_activations}).")

    cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
    if not cart or not cart.products:
        return await message.answer("🛒 Ваша корзина пуста.")

    cart.promo_id = promo.id
    await session.commit()

    await message.answer(
        f"✅ Промокод <b>{promo.code}</b> активирован! Скидка {promo.discount_percent:.0f}%",
        parse_mode="HTML"
    )
    await state.clear()



@user_router.callback_query(F.data == "remove_from_cart")
async def show_remove_from_cart(call: types.CallbackQuery, session: AsyncSession):
    cart = await session.scalar(select(Cart).where(Cart.user_id == call.from_user.id))
    
    if not cart or not cart.products:
        return await call.answer("🛒 Корзина пуста.", show_alert=True)
    
    btns = {}
    for product_id, data in cart.products.items():
        product = await session.scalar(select(Product).where(Product.id == int(product_id)))
        if not product:
            continue
        quantity = data.get("quantity", 0)
        btns[f"{product.title} (x{quantity})"] = f"remove_product:{product_id}"
    
    btns["⏪ Назад к корзине"] = "back_to_cart"
    
    kbrd = get_callback_btns(btns=btns, sizes=(1,))
    await call.message.edit_text(
        "🗑 <b>Выберите товар для удаления:</b>",
        reply_markup=kbrd,
        parse_mode="HTML"
    )
    await call.answer()


@user_router.callback_query(F.data == "back_to_cart")
async def back_to_cart(call: types.CallbackQuery, session: AsyncSession):
    cart = await session.scalar(select(Cart).where(Cart.user_id == call.from_user.id))
    
    if not cart or not cart.products:
        return await call.message.edit_text("🛒 Ваша корзина пуста.")
    
    text, kbrd = await render_cart(cart, session)
    await call.message.edit_text(text, reply_markup=kbrd, parse_mode="HTML")
    await call.answer()


@user_router.callback_query(F.data.startswith("remove_product:"))
async def remove_product_from_cart(call: types.CallbackQuery, session: AsyncSession):
    product_id = int(call.data.split(":")[1])
    cart = await session.scalar(select(Cart).where(Cart.user_id == call.from_user.id))
    
    if not cart or not cart.products:
        return await call.answer("🛒 Корзина пуста.", show_alert=True)
    
    product_key = str(product_id)
    if product_key not in cart.products:
        return await call.answer("❌ Товар не найден в корзине.", show_alert=True)
    
    product = await session.scalar(select(Product).where(Product.id == product_id))
    product_name = product.title if product else f"Товар #{product_id}"
    products = dict(cart.products)
    del products[product_key]
    cart.products = products
    flag_modified(cart, "products")
    await session.commit()
    
    await call.answer(f"✅ {product_name} удален из корзины", show_alert=True)
    
    if not cart.products:
        await call.message.edit_text("🛒 Ваша корзина пуста.")
    else:
        text, kbrd = await render_cart(cart, session)
        await call.message.edit_text(text, reply_markup=kbrd, parse_mode="HTML")


@user_router.callback_query(F.data == "clear_cart")
async def clear_cart(call: types.CallbackQuery, session: AsyncSession):
    cart = await session.scalar(select(Cart).where(Cart.user_id == call.from_user.id))
    if not cart or not cart.products:
        return await call.answer("Корзина уже пуста.", show_alert=True)

    cart.products = {}
    flag_modified(cart, "products")
    await session.commit()

    await call.message.edit_text("🧹 Корзина очищена.")
    await call.answer()


@user_router.callback_query(F.data == "proceed_to_checkout")
async def proceed_to_checkout(call: types.CallbackQuery, session: AsyncSession, state: FSMContext):
    user_id = call.from_user.id
    cart = await session.scalar(select(Cart).where(Cart.user_id == user_id))
    if not cart or not cart.products:
        return await call.answer("❌ В корзине нет товаров", show_alert=True)

    total_amount = sum(data["quantity"] * data["price"] for data in cart.products.values())
    if total_amount < 1500:
        return await call.message.answer("❌ Минимальная сумма заказа 1500руб.")
    discount_percent = 0
    promo_id = None

    db_user = await session.scalar(select(User).where(User.user_id == user_id))
    if not db_user or not db_user.contact_data or not db_user.contact_data.get(
            "full_name") or not db_user.contact_data.get("address") or not db_user.contact_data.get("phone"):
        await call.message.answer("📋 Перед оформлением заказа укажите ваши контактные данные.\nВведите ваше ФИО:")
        await state.set_state(ContactDataForm.full_name)
        return

    if cart.promo_id:
        promo = await session.get(PromoCode, cart.promo_id)
        if promo:
            discount_percent = promo.discount_percent
            total_amount = total_amount * (1 - discount_percent / 100)
            promo_id = promo.id

    new_order = Order(
        products=cart.products,
        user_id=user_id,
        amount=total_amount,
        status="pending",
        discount_percent=discount_percent,
        promo_id=promo_id
    )
    session.add(new_order)
    await session.commit()

    return_url = BOT_URL
    payment_info = await create_yookassa_payment(total_amount, new_order.id, return_url)

    new_order.payment_link = payment_info["confirmation_url"]
    new_order.status = "waiting_payment"
    new_order.payment_id = payment_info["payment_id"]
    await session.commit()

    text = f"""
💳 Для оплаты перейдите по ссылке:
<a href='{new_order.payment_link}'>Оплатить</a>
После оплаты нажмите кнопку ниже, чтобы проверить статус.
"""
    kbrd = get_inlineMix_btns(btns={
        "💎 Оплатить": f"{new_order.payment_link}",
        "🔄 Проверить оплату": f"check_payment:{new_order.id}"
    }, sizes=(1,))

    await call.message.answer(text=text, reply_markup=kbrd, parse_mode="HTML")


@user_router.message(ContactDataForm.full_name)
async def process_full_name(message: types.Message, state: FSMContext):
    await state.update_data(full_name=message.text)
    await message.answer("📞 Теперь введите ваш контактный номер телефона:")
    await state.set_state(ContactDataForm.phone)


@user_router.message(ContactDataForm.phone)
async def process_full_name(message: types.Message, state: FSMContext):
    await state.update_data(phone=message.text)
    await message.answer("🏠 Теперь введите ваш адрес доставки:")
    await state.set_state(ContactDataForm.address)


@user_router.message(ContactDataForm.address)
async def process_address(message: types.Message, state: FSMContext, session: AsyncSession):
    user_id = message.from_user.id
    data = await state.get_data()

    db_user = await session.scalar(select(User).where(User.user_id == user_id))
    if not db_user:
        db_user = User(user_id=user_id, username=message.from_user.username)
        session.add(db_user)

    db_user.contact_data = {
        "full_name": data["full_name"],
        "address": message.text,
        "phone": data["phone"],
    }

    await session.commit()
    await message.answer("✅ Контактные данные сохранены! Теперь можете оформить заказ.")
    await state.clear()


@user_router.callback_query(F.data.startswith("check_payment:"))
async def check_payment_handler(call: types.CallbackQuery, session: AsyncSession):
    order_id = int(call.data.split(":")[1])
    order = await session.get(Order, order_id)
    if not order or not order.payment_link:
        return await call.answer("❌ Заказ не найден", show_alert=True)

    status = await check_payment_status(order.payment_id)

    if status == "succeeded":
        order.status = "paid"
        order.paid_at = datetime.utcnow()

        if order.promo_id:
            promo = await session.get(PromoCode, order.promo_id)
            if promo:
                if promo.max_activations is None or promo.activations < promo.max_activations:
                    used = promo.used_by or []
                    if call.from_user.id not in used:
                        used.append(call.from_user.id)
                        promo.used_by = used
                        promo.activations += 1
                        await session.commit()

        cart = await session.scalar(select(Cart).where(Cart.user_id == call.from_user.id))
        if cart:
            cart.products = {}
            cart.promo_id = None
            await session.commit()

        await session.commit()
        user = await orm_get_user(session=session, user_id=call.from_user.id)
        order_items_text = ""
        total_sum = 0
        if order.products:
            for product_id, data in order.products.items():
                product = await session.get(Product, int(product_id))
                if not product:
                    continue

                quantity = data.get("quantity", 0)
                price = data.get("price", product.price if hasattr(product, "price") else 0)
                subtotal = quantity * price
                total_sum += subtotal
                order_items_text += (
                    f"- {product.title} × {quantity} руб. = {subtotal:.2f}руб "
                    f"(цена: {price:.2f}руб)\n"
                )
        await call.message.edit_text(f"✅ Оплата прошла успешно! Заказ #{order.id} оплачен.")
        admin_text = f'''
✅ Поступила оплата по заказу №{order.id}

🛒 Состав заказа:
{order_items_text or "Нет данных о товарах"}

💰 Сумма: {total_sum:.2f}руб
@{call.from_user.username}

👤 Покупатель:
{user.contact_data.get("full_name") or ""}
📞 {user.contact_data.get("phone") or ""}
🏠 {user.contact_data.get("address") or ""}
        '''
        admin_kbrd = get_callback_btns(btns={
            "✅Одобрить": f"allow:{user.user_id}:{order.id}",
            "❌Отклонить": f"deny:{user.user_id}:{order.id}"
        })
        await call.message.bot.send_message(chat_id=ADMIN_CHAT_ID, text=admin_text, reply_markup=admin_kbrd)
    elif status in ("pending", "waiting_for_capture"):
        await call.answer("⏳ Оплата ещё не подтверждена. Попробуйте позже.")
    elif status == "canceled":
        order.status = "canceled"
        await session.commit()
        await call.message.edit_text("❌ Оплата отменена.")
    else:
        await call.answer(f"Статус: {status}")


@user_router.message(F.text == "История покупок🕒")
async def order_history(message: Union[types.Message, types.CallbackQuery], session: AsyncSession):
    user_id = message.from_user.id

    orders = (
        await session.execute(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
        )
    ).scalars().all()

    if not orders:
        if isinstance(message, types.CallbackQuery):
            return await message.message.answer("🕒 У вас пока нет заказов.")
        else:
            return await message.answer("🕒 У вас пока нет заказов.")

    buttons = []
    for order in orders:
        order_statuses = {
            "paid": "💎",
            "approved": "✅",
            "collected": "📦",
            "sent": "🎁",
            "waiting_payment": "🕒"
        }
        icon = order_statuses[order.status] or "❌"
        date_str = order.created_at.strftime("%d.%m.%Y %H:%M")
        buttons.append(
            [types.InlineKeyboardButton(
                text=f"{icon} Заказ #{order.id} | {date_str}",
                callback_data=f"view_order:{order.id}"
            )]
        )

    markup = types.InlineKeyboardMarkup(inline_keyboard=buttons)
    if isinstance(message, types.CallbackQuery):
        await message.message.answer("📜 <b>История ваших заказов:</b>", reply_markup=markup, parse_mode="HTML")
    else:
        await message.answer("📜 <b>История ваших заказов:</b>", reply_markup=markup, parse_mode="HTML")


@user_router.callback_query(F.data.startswith("view_order:"))
async def view_order(call: types.CallbackQuery, session: AsyncSession):
    order_id = int(call.data.split(":")[1])
    order = await session.get(Order, order_id)

    if not order:
        return await call.answer("❌ Заказ не найден", show_alert=True)

    # Основные данные
    created = order.created_at.strftime("%d.%m.%Y %H:%M")
    order_statuses = {
        "paid": "💎Оплачен",
        "approved": "✅Принят",
        "collected": "📦Собран",
        "sent": "🎁Отправлен",
        "waiting_payment": "🕒 В ожидании оплаты"
    }
    status_icon = order_statuses[order.status] or "⌛ В ожидании оплаты"
    text_lines = [
        f"<b>🧾 Заказ №{order.id}</b>",
        f"📅 <b>Дата:</b> {created}",
        f"💳 <b>Статус:</b> {status_icon}\n"
    ]

    total = 0
    for pid, data in order.products.items():
        product = await session.scalar(select(Product).where(Product.id == int(pid)))
        if not product:
            continue
        qty = data["quantity"]
        price = data["price"]
        subtotal = qty * price
        total += subtotal
        text_lines.append(
            f"• <b>{product.title}</b> — {qty} шт × {price:.2f} = {subtotal:.2f} руб."
        )

    text_lines.append(f"\n<b>Итого:</b> <code>{total:.2f}</code> руб.")

    if order.discount_percent:
        discount = order.discount_percent
        discounted = total * (1 - discount / 100)
        text_lines.append(
            f"🎟 Промокод — скидка <b>{discount:.0f}%</b>\n"
            f"<b>Итого со скидкой:</b> <code>{discounted:.2f}</code> руб."
        )

    kbrd = types.InlineKeyboardMarkup(
        inline_keyboard=[
            [types.InlineKeyboardButton(text="⬅️ Назад", callback_data="back_to_history")]
        ]
    )

    await call.message.edit_text("\n".join(text_lines), reply_markup=kbrd, parse_mode="HTML")
    await call.answer()

@user_router.callback_query(F.data == "back_to_history")
async def back_to_history(message: types.CallbackQuery, session: AsyncSession):
    user_id = message.from_user.id

    orders = (
        await session.execute(
            select(Order)
            .where(Order.user_id == user_id)
            .order_by(Order.created_at.desc())
        )
    ).scalars().all()

    if not orders:
        if isinstance(message, types.CallbackQuery):
            return await message.message.answer("🕒 У вас пока нет заказов.")
        else:
            return await message.answer("🕒 У вас пока нет заказов.")

    buttons = []
    for order in orders:
        order_statuses = {
            "paid": "💎",
            "approved": "✅",
            "collected": "📦",
            "sent": "🎁",
            "waiting_payment": "🕒"
        }
        icon = order_statuses[order.status] or "❌"
        date_str = order.created_at.strftime("%d.%m.%Y %H:%M")
        buttons.append(
            [types.InlineKeyboardButton(
                text=f"{icon} Заказ #{order.id} | {date_str}",
                callback_data=f"view_order:{order.id}"
            )]
        )

    markup = types.InlineKeyboardMarkup(inline_keyboard=buttons)
    if isinstance(message, types.CallbackQuery):
        await message.message.answer("📜 <b>История ваших заказов:</b>", reply_markup=markup, parse_mode="HTML")
    else:
        await message.answer("📜 <b>История ваших заказов:</b>", reply_markup=markup, parse_mode="HTML")


def replace_status(text: str, new_status: str) -> str:
    """Заменяет старый статус заказа в начале сообщения на новый"""
    pattern = r"^(✅ ЗАКАЗ ОДОБРЕН|📦 ЗАКАЗ СОБРАН|🚚 ЗАКАЗ ОТПРАВЛЕН|❌ ЗАКАЗ ОТКЛОНЁН)\n\n"
    if re.match(pattern, text):
        return re.sub(pattern, f"{new_status}\n\n", text, count=1)
    else:
        return f"{new_status}\n\n{text}"


@user_router.callback_query(F.data.startswith("allow:"))
async def allow_order(call: types.CallbackQuery, session: AsyncSession):
    _, user_id, order_id = call.data.split(":")
    user_id, order_id = int(user_id), int(order_id)

    # Отправляем уведомление пользователю
    await call.bot.send_message(
        user_id,
        f"✅ Ваш заказ №{order_id} одобрен! Ожидайте сборки."
    )

    order = await session.get(Order, order_id)
    if order:
        order.status = "approved"
        await session.commit()

    new_text = replace_status(call.message.text, "✅ ЗАКАЗ ОДОБРЕН")

    kbrd = get_callback_btns(btns={
        "📦 Собрано": f"collected:{user_id}:{order_id}"
    })

    await call.message.edit_text(new_text, reply_markup=kbrd)
    await call.answer("Заказ одобрен.")


@user_router.callback_query(F.data.startswith("collected:"))
async def collected_order(call: types.CallbackQuery, session: AsyncSession):
    _, user_id, order_id = call.data.split(":")
    user_id, order_id = int(user_id), int(order_id)

    await call.bot.send_message(
        user_id,
        f"📦 Ваш заказ №{order_id} собран и готов к отправке!"
    )

    order = await session.get(Order, order_id)
    if order:
        order.status = "collected"
        order.updated_at = datetime.utcnow()
        await session.commit()

    new_text = replace_status(call.message.text, "📦 ЗАКАЗ СОБРАН")

    kbrd = get_callback_btns(btns={
        "🚚 Отправлено": f"sent:{user_id}:{order_id}"
    })

    await call.message.edit_text(new_text, reply_markup=kbrd)
    await call.answer("Заказ отмечен как собран.")


@user_router.callback_query(F.data.startswith("sent:"))
async def sent_order(call: types.CallbackQuery, session: AsyncSession):
    _, user_id, order_id = call.data.split(":")
    user_id, order_id = int(user_id), int(order_id)

    await call.bot.send_message(
        user_id,
        f"🚚 Ваш заказ №{order_id} отправлен! Ожидайте доставку."
    )

    order = await session.get(Order, order_id)
    if order:
        order.status = "sent"
        order.updated_at = datetime.utcnow()
        await session.commit()

    new_text = replace_status(call.message.text, "🚚 ЗАКАЗ ОТПРАВЛЕН")

    await call.message.edit_text(new_text, reply_markup=None)
    await call.answer("Заказ отмечен как отправленный.")


@user_router.callback_query(F.data.startswith("deny:"))
async def deny_order(call: types.CallbackQuery):
    _, user_id, order_id = call.data.split(":")

    # Отправляем пользователю уведомление
    await call.bot.send_message(
        int(user_id),
        f"Ваш заказ №{order_id} отклонён ❌. Свяжитесь с поддержкой для уточнения деталей."
    )

    new_text = f"❌ ЗАКАЗ ОТКЛОНЁН\n\n{call.message.text}"
    await call.message.edit_text(new_text)

    await call.answer("Заказ отклонён.")