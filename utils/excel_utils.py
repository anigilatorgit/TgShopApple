import re
import io
from typing import List, Optional, Tuple
from openpyxl import Workbook, load_workbook
from openpyxl.styles import Font, PatternFill
from sqlalchemy.ext.asyncio import AsyncSession
from sqlalchemy import select

from database.models import Product, Category


def parse_description(description: Optional[str]) -> Tuple[Optional[str], Optional[str], Optional[str]]:
    if not description:
        return None, None, None
    
    caliber = None
    shots = None
    packaging = None
    
    caliber_match = re.search(r'Калибров\s*:\s*([0-9.]+)', description, re.IGNORECASE)
    if caliber_match:
        caliber = caliber_match.group(1)
    
    shots_match = re.search(r'Выстрелов\s*:\s*(\d+)', description, re.IGNORECASE)
    if shots_match:
        shots = shots_match.group(1)
    
    packaging_match = re.search(r'Фасовка\s*:\s*([^\n]+)', description, re.IGNORECASE)
    if packaging_match:
        packaging = packaging_match.group(1).strip()
    
    return caliber, shots, packaging


def format_title_for_export(title: str, caliber: Optional[str], shots: Optional[str]) -> str:
    if caliber and shots:
        base_title = re.sub(r'\s*\([0-9.]+\*\d+\)\s*$', '', title).strip()
        return f"{base_title} ({caliber}*{shots})"
    return title


def format_description_for_export(caliber: Optional[str], shots: Optional[str], packaging: Optional[str]) -> str:
    parts = []
    if caliber:
        parts.append(f"Калибров : {caliber}")
    if shots:
        parts.append(f"Выстрелов : {shots}")
    if packaging:
        parts.append(f"Фасовка : {packaging}")
    
    return "\n".join(parts) if parts else ""


async def export_to_excel(session: AsyncSession) -> io.BytesIO:
    result = await session.execute(
        select(Product, Category).join(Category, Product.category_id == Category.id)
    )
    rows = result.all()
    
    wb = Workbook()
    ws = wb.active
    ws.title = "Товары"
    
    headers = ["Категория", "Название", "Калибр", "Выстрелов", "Фасовка", "Цена"]
    ws.append(headers)
    
    header_fill = PatternFill(start_color="FFFF00", end_color="FFFF00", fill_type="solid")
    header_font = Font(bold=True)
    
    for cell in ws[1]:
        cell.fill = header_fill
        cell.font = header_font
    
    for product, category in rows:
        caliber, shots, packaging = parse_description(product.description)
        title = format_title_for_export(product.title, caliber, shots)
        price_formatted = f"{product.price:,.2f}"
        price_str = price_formatted.replace(",", " ").replace(".", ",") + " P"
        
        ws.append([
            category.name,
            title,
            caliber or "",
            shots or "",
            packaging or "",
            price_str
        ])
    
    excel_file = io.BytesIO()
    wb.save(excel_file)
    excel_file.seek(0)
    
    return excel_file


async def import_from_excel(session: AsyncSession, file_content: bytes) -> Tuple[int, int, List[str]]:
    errors = []
    created_products = 0
    created_categories = 0
    
    try:
        result_products = await session.execute(select(Product))
        existing_products = result_products.scalars().all()
        for product in existing_products:
            await session.delete(product)
        
        result_categories = await session.execute(select(Category))
        existing_categories_list = result_categories.scalars().all()
        for category in existing_categories_list:
            await session.delete(category)
        
        await session.commit()
    except Exception as e:
        errors.append(f"Ошибка при удалении старых данных: {str(e)}")
        await session.rollback()
    
    excel_file = io.BytesIO(file_content)
    wb = load_workbook(excel_file, data_only=True)
    ws = wb.active
    
    existing_categories = {}
    max_row = ws.max_row
    
    for row_idx in range(2, max_row + 1):
        try:
            row = [cell.value if cell.value is not None else None for cell in ws[row_idx]]
            
            if all(cell is None or (isinstance(cell, str) and not cell.strip()) for cell in row):
                continue
            
            category_name = str(row[0]).strip() if row[0] is not None and str(row[0]).strip() else None
            title = str(row[1]).strip() if row[1] is not None and str(row[1]).strip() else None
            
            caliber_val = row[2] if len(row) > 2 else None
            caliber = str(caliber_val).strip() if caliber_val is not None and str(caliber_val).strip() else None
            
            shots_val = row[3] if len(row) > 3 else None
            shots = str(shots_val).strip() if shots_val is not None and str(shots_val).strip() else None
            
            packaging = str(row[4]).strip() if len(row) > 4 and row[4] is not None and str(row[4]).strip() else None
            price_str = str(row[5]).strip() if len(row) > 5 and row[5] is not None and str(row[5]).strip() else None
            
            if not category_name or not title or not price_str:
                continue
            
            try:
                price_clean = price_str.replace("P", "").replace(" ", "").replace(",", ".")
                price = float(price_clean)
            except (ValueError, AttributeError):
                errors.append(f"Строка {row_idx}: неверный формат цены: {price_str}")
                continue
            
            if category_name in existing_categories:
                category = existing_categories[category_name]
            else:
                category = Category(name=category_name, description=None)
                session.add(category)
                await session.flush()
                existing_categories[category_name] = category
                created_categories += 1
            
            if caliber and shots:
                base_title = re.sub(r'\s*\([0-9.]+\*\d+\)\s*$', '', title).strip()
                final_title = f"{base_title} ({caliber}*{shots})"
            else:
                final_title = title
            
            description_parts = []
            if caliber:
                description_parts.append(f"Калибров : {caliber}")
            if shots:
                description_parts.append(f"Выстрелов : {shots}")
            if packaging:
                description_parts.append(f"Фасовка : {packaging}")
            
            description = "\n".join(description_parts) if description_parts else None
            
            product = Product(
                title=final_title,
                description=description,
                category_id=category.id,
                photo_id=None,
                price=price
            )
            
            session.add(product)
            created_products += 1
            
        except Exception as e:
            errors.append(f"Строка {row_idx}: ошибка - {str(e)}")
            continue
    
    try:
        await session.commit()
    except Exception as e:
        errors.append(f"Ошибка при сохранении в БД: {str(e)}")
        await session.rollback()
    
    return created_products, created_categories, errors

