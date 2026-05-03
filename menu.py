"""Menu Routes — public read + admin CRUD"""

from fastapi import APIRouter, HTTPException, Depends, Query
from bson import ObjectId
from datetime import datetime
from typing import Optional, List
import logging

from core.database import get_db
from core.security import get_current_admin
from models.schemas import MenuItemCreate, MenuItemUpdate, SuccessResponse

router = APIRouter()
logger = logging.getLogger("dreamland.menu")


def _serialize(item: dict) -> dict:
    item["id"] = str(item.pop("_id"))
    return item


# ── PUBLIC: Get all menu items ────────────────────────────────────
@router.get("/", summary="Get full menu (public)")
async def get_menu(
    category: Optional[str] = Query(None),
    vegetarian: Optional[bool] = Query(None),
    available: bool = Query(True),
    db=Depends(get_db),
):
    query: dict = {}
    if available:
        query["is_available"] = True
    if category:
        query["category"] = category.lower()
    if vegetarian is not None:
        query["is_vegetarian"] = vegetarian

    items = await db.menu_items.find(query).sort("category", 1).to_list(200)
    return {"success": True, "count": len(items), "data": [_serialize(i) for i in items]}


# ── PUBLIC: Get single item ───────────────────────────────────────
@router.get("/{item_id}", summary="Get single menu item")
async def get_menu_item(item_id: str, db=Depends(get_db)):
    if not ObjectId.is_valid(item_id):
        raise HTTPException(400, "Invalid item ID")
    item = await db.menu_items.find_one({"_id": ObjectId(item_id)})
    if not item:
        raise HTTPException(404, "Menu item not found")
    return {"success": True, "data": _serialize(item)}


# ── ADMIN: Create menu item ───────────────────────────────────────
@router.post("/", summary="Create menu item (admin)")
async def create_menu_item(
    body: MenuItemCreate,
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    now = datetime.utcnow()
    doc = body.model_dump()
    doc["created_at"] = now
    doc["updated_at"] = now

    result = await db.menu_items.insert_one(doc)
    created = await db.menu_items.find_one({"_id": result.inserted_id})
    logger.info(f"Menu item created: {body.name} by {admin.get('sub')}")
    return {"success": True, "message": "Menu item created", "data": _serialize(created)}


# ── ADMIN: Update menu item ───────────────────────────────────────
@router.put("/{item_id}", summary="Update menu item (admin)")
async def update_menu_item(
    item_id: str,
    body: MenuItemUpdate,
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    if not ObjectId.is_valid(item_id):
        raise HTTPException(400, "Invalid item ID")

    update_data = {k: v for k, v in body.model_dump().items() if v is not None}
    if not update_data:
        raise HTTPException(400, "No fields to update")

    update_data["updated_at"] = datetime.utcnow()
    result = await db.menu_items.update_one(
        {"_id": ObjectId(item_id)}, {"$set": update_data}
    )
    if result.matched_count == 0:
        raise HTTPException(404, "Menu item not found")

    updated = await db.menu_items.find_one({"_id": ObjectId(item_id)})
    logger.info(f"Menu item {item_id} updated by {admin.get('sub')}")
    return {"success": True, "message": "Updated", "data": _serialize(updated)}


# ── ADMIN: Delete menu item ───────────────────────────────────────
@router.delete("/{item_id}", summary="Delete menu item (admin)")
async def delete_menu_item(
    item_id: str,
    db=Depends(get_db),
    admin=Depends(get_current_admin),
):
    if not ObjectId.is_valid(item_id):
        raise HTTPException(400, "Invalid item ID")

    result = await db.menu_items.delete_one({"_id": ObjectId(item_id)})
    if result.deleted_count == 0:
        raise HTTPException(404, "Menu item not found")

    logger.info(f"Menu item {item_id} deleted by {admin.get('sub')}")
    return {"success": True, "message": "Menu item deleted"}


# ── ADMIN: Seed default menu ──────────────────────────────────────
@router.post("/seed/defaults", summary="Seed default menu (admin, run once)")
async def seed_menu(db=Depends(get_db), admin=Depends(get_current_admin)):
    count = await db.menu_items.count_documents({})
    if count > 0:
        return {"success": False, "message": f"Menu already has {count} items. Delete first."}

    defaults = [
        {"name":"Chicken Tikka","category":"starter","price":220,"description":"Tender chicken thighs marinated in yoghurt & spices, tandoor-grilled to smoky perfection.","image_url":"https://images.unsplash.com/photo-1599487488170-d11ec9c172f0?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"medium","tags":["popular","tandoor"]},
        {"name":"Paneer Tikka","category":"starter","price":200,"description":"Succulent cottage cheese cubes in vibrant spice marinade, char-grilled on skewers.","image_url":"https://images.unsplash.com/photo-1567188040759-fb8a883dc6d8?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"medium","tags":["vegetarian","popular"]},
        {"name":"Veg Spring Rolls","category":"starter","price":150,"description":"Crispy golden rolls bursting with fresh vegetables, served with house dipping sauce.","image_url":"https://images.unsplash.com/photo-1548943487-a2e4e43b4853?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","crispy"]},
        {"name":"Crispy Corn","category":"starter","price":140,"description":"Sweet corn kernels flash-fried in seasoned batter with herbs and chilli flakes.","image_url":"https://images.unsplash.com/photo-1565299585323-38d6b0865b47?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"medium","tags":["vegetarian","snack"]},
        {"name":"Chicken Lollipop","category":"starter","price":240,"description":"Indo-Chinese chicken winglets in a fiery red marinade, fried until irresistibly crispy.","image_url":"https://images.unsplash.com/photo-1562967916-eb82221dfb92?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"hot","tags":["spicy","indo-chinese"]},
        {"name":"Butter Chicken","category":"main","price":320,"description":"Classic Punjabi murgh makhani in a velvety tomato-cream sauce — rich, aromatic, legendary.","image_url":"https://images.unsplash.com/photo-1588166524941-3bf61a9c41db?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"medium","tags":["bestseller","creamy"]},
        {"name":"Chicken Biryani","category":"main","price":280,"description":"Fragrant aged basmati slow-cooked dum-style with tender chicken and whole spices.","image_url":"https://images.unsplash.com/photo-1563379091339-03b21ab4a4f8?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"medium","tags":["bestseller","dum","rice"]},
        {"name":"Mutton Rogan Josh","category":"main","price":380,"description":"Kashmiri slow-braised mutton in bold, wine-red spiced gravy — deeply soulful.","image_url":"https://images.unsplash.com/photo-1585937421612-70a008356fbe?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"hot","tags":["premium","kashmiri"]},
        {"name":"Paneer Butter Masala","category":"main","price":260,"description":"Silky cottage cheese cubes bathed in a decadent tomato-cashew cream gravy.","image_url":"https://images.unsplash.com/photo-1601050690597-df0568f70950?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","creamy","bestseller"]},
        {"name":"Dal Makhani","category":"main","price":220,"description":"Whole black lentils slow-simmered overnight with butter and cream — comfort perfected.","image_url":"https://images.unsplash.com/photo-1606471191009-63994c3166f8?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","slow-cooked"]},
        {"name":"Veg Pulao","category":"main","price":200,"description":"Fragrant basmati steamed with seasonal vegetables, whole spices and saffron.","image_url":"https://images.unsplash.com/photo-1512058564366-18510be2db19?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","rice","light"]},
        {"name":"Fish Curry","category":"main","price":300,"description":"Coastal-style fresh catch simmered in a tangy coconut and spice-forward curry.","image_url":"https://images.unsplash.com/photo-1565557623262-b51c2513a641?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"medium","tags":["seafood","coastal"]},
        {"name":"Hakka Noodles","category":"chinese","price":180,"description":"Wok-tossed noodles with crunchy vegetables in classic Chinese-style seasoning.","image_url":"https://images.unsplash.com/photo-1569050467447-ce54b3bbc37d?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","wok"]},
        {"name":"Schezwan Fried Rice","category":"chinese","price":190,"description":"Fiery wok-fried rice with vegetables in our house-made Schezwan sauce.","image_url":"https://images.unsplash.com/photo-1603133872878-684f208fb84b?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"very_hot","tags":["vegetarian","spicy","wok"]},
        {"name":"Chili Chicken","category":"chinese","price":260,"description":"Crispy chicken tossed in chilli-garlic sauce with bell peppers and spring onions.","image_url":"https://images.unsplash.com/photo-1562967916-eb82221dfb92?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"hot","tags":["spicy","popular"]},
        {"name":"Veg Manchurian","category":"chinese","price":200,"description":"Crispy vegetable dumplings in tangy, umami-rich Manchurian gravy.","image_url":"https://images.unsplash.com/photo-1569050467447-ce54b3bbc37d?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"medium","tags":["vegetarian","gravy"]},
        {"name":"Margherita Pizza","category":"fastfood","price":250,"description":"Stone-baked with house tomato sauce, fresh mozzarella and fragrant basil.","image_url":"https://images.unsplash.com/photo-1574071318508-1cdbab80d002?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","italian","baked"]},
        {"name":"Veg Burger","category":"fastfood","price":120,"description":"Spiced veggie patty with crisp lettuce, tomato and our signature sauce in a brioche bun.","image_url":"https://images.unsplash.com/photo-1568901346375-23c9450c58cd?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","quick"]},
        {"name":"Chicken Burger","category":"fastfood","price":150,"description":"Juicy grilled chicken breast with sriracha mayo, pickles and cheddar on brioche.","image_url":"https://images.unsplash.com/photo-1553979459-d2229ba7433a?w=480&h=320&fit=crop","is_vegetarian":False,"spice_level":"medium","tags":["grilled","popular"]},
        {"name":"French Fries","category":"fastfood","price":100,"description":"Double-fried golden potatoes — impossibly crispy outside, fluffy within. Served with dip.","image_url":"https://images.unsplash.com/photo-1573080496219-bb080dd4f877?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","snack","crispy"]},
        {"name":"Gulab Jamun","category":"dessert","price":90,"description":"Warm milk-solid dumplings in rose-scented sugar syrup, served with saffron ice cream.","image_url":"https://images.unsplash.com/photo-1570197788417-0e82375c9371?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","traditional","sweet"]},
        {"name":"Chocolate Brownie","category":"dessert","price":140,"description":"Fudgy warm brownie with a molten centre, topped with vanilla bean ice cream.","image_url":"https://images.unsplash.com/photo-1606313564200-e75d5e30476c?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","chocolate","bestseller"]},
        {"name":"Ice Cream Sundae","category":"dessert","price":120,"description":"Three scoops of premium ice cream with hot fudge, whipped cream and roasted nuts.","image_url":"https://images.unsplash.com/photo-1563805042-7684c019e1cb?w=480&h=320&fit=crop","is_vegetarian":True,"spice_level":"mild","tags":["vegetarian","cold","premium"]},
    ]
    now = datetime.utcnow()
    for item in defaults:
        item["is_available"] = True
        item["created_at"] = now
        item["updated_at"] = now

    await db.menu_items.insert_many(defaults)
    return {"success": True, "message": f"Seeded {len(defaults)} menu items"}
