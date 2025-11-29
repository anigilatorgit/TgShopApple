from aiogram.fsm.state import StatesGroup, State


class OrderPayment(StatesGroup):
    price = State()
    waiting_for_text = State()

    async def clear(self) -> None:
        await self.set_state(state=None)
        await self.set_data({})


class AddCategoryState(StatesGroup):
    name = State()
    description = State()
    confirmation = State()

    async def clear(self) -> None:
        await self.set_state(state=None)
        await self.set_data({})


class EditCategoryState(StatesGroup):
    name = State()
    description = State()
    confirmation = State()


class AddProductState(StatesGroup):
    title = State()
    description = State()
    category = State()
    photo = State()
    price = State()
    confirmation = State()


class EditProductState(StatesGroup):
    title = State()
    description = State()
    price = State()
    confirmation = State()


class CartState(StatesGroup):
    waiting_quantity = State()


class PromoCodeFSM(StatesGroup):
    code = State()
    discount = State()
    max_activations = State()


class PromoFSM(StatesGroup):
    waiting_for_code = State()


class BroadcastState(StatesGroup):
    waiting_for_message = State()


class ContactDataForm(StatesGroup):
    full_name = State()
    address = State()
    phone = State()


class ExcelImportState(StatesGroup):
    waiting_for_file = State()