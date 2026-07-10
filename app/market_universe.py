from __future__ import annotations

from typing import Any


STAR = "\u2605"
WEARS = ("Factory New", "Minimal Wear", "Field-Tested", "Well-Worn", "Battle-Scarred")

KNIFE_TYPES = (
    "Bayonet",
    "Bowie Knife",
    "Butterfly Knife",
    "Classic Knife",
    "Falchion Knife",
    "Flip Knife",
    "Gut Knife",
    "Huntsman Knife",
    "Karambit",
    "Kukri Knife",
    "M9 Bayonet",
    "Navaja Knife",
    "Nomad Knife",
    "Paracord Knife",
    "Shadow Daggers",
    "Skeleton Knife",
    "Stiletto Knife",
    "Survival Knife",
    "Talon Knife",
    "Ursus Knife",
)

KNIFE_FINISH_WEAR_MAP: dict[str, tuple[str, ...]] = {
    "Autotronic": WEARS,
    "Black Laminate": WEARS,
    "Blue Steel": WEARS,
    "Boreal Forest": WEARS,
    "Bright Water": ("Factory New", "Minimal Wear", "Field-Tested"),
    "Case Hardened": WEARS,
    "Crimson Web": WEARS,
    "Damascus Steel": WEARS,
    "Doppler": ("Factory New", "Minimal Wear"),
    "Fade": ("Factory New", "Minimal Wear"),
    "Forest DDPAT": WEARS,
    "Freehand": ("Factory New", "Minimal Wear", "Field-Tested"),
    "Gamma Doppler": ("Factory New", "Minimal Wear"),
    "Lore": WEARS,
    "Marble Fade": ("Factory New", "Minimal Wear"),
    "Night": WEARS,
    "Rust Coat": ("Well-Worn", "Battle-Scarred"),
    "Safari Mesh": WEARS,
    "Scorched": WEARS,
    "Slaughter": ("Factory New", "Minimal Wear", "Field-Tested"),
    "Stained": WEARS,
    "Tiger Tooth": ("Factory New", "Minimal Wear"),
    "Ultraviolet": WEARS,
    "Urban Masked": WEARS,
}

GLOVE_SKINS: dict[str, tuple[str, ...]] = {
    "Bloodhound Gloves": ("Bronzed", "Charred", "Guerrilla", "Snakebite"),
    "Broken Fang Gloves": ("Jade", "Needle Point", "Unhinged", "Yellow-banded"),
    "Driver Gloves": (
        "Black Tie",
        "Convoy",
        "Crimson Weave",
        "Diamondback",
        "Imperial Plaid",
        "King Snake",
        "Lunar Weave",
        "Overtake",
        "Queen Jaguar",
        "Racing Green",
        "Rezan the Red",
        "Snow Leopard",
    ),
    "Hand Wraps": (
        "Arboreal",
        "Badlands",
        "CAUTION!",
        "Cobalt Skulls",
        "Constrictor",
        "Desert Shamagh",
        "Duct Tape",
        "Giraffe",
        "Leather",
        "Overprint",
        "Slaughter",
        "Spruce DDPAT",
    ),
    "Hydra Gloves": ("Case Hardened", "Emerald", "Mangrove", "Rattler"),
    "Moto Gloves": (
        "3rd Commando Company",
        "Blood Pressure",
        "Boom!",
        "Cool Mint",
        "Eclipse",
        "Finish Line",
        "Polygon",
        "POW!",
        "Smoke Out",
        "Spearmint",
        "Transport",
        "Turtle",
    ),
    "Specialist Gloves": (
        "Buckshot",
        "Crimson Kimono",
        "Crimson Web",
        "Emerald Web",
        "Fade",
        "Field Agent",
        "Forest DDPAT",
        "Foundation",
        "Lt. Commander",
        "Marble Fade",
        "Mogul",
        "Tiger Strike",
    ),
    "Sport Gloves": (
        "Amphibious",
        "Arid",
        "Big Game",
        "Bronze Morph",
        "Hedge Maze",
        "Nocts",
        "Omega",
        "Pandora's Box",
        "Scarlet Shamagh",
        "Slingshot",
        "Superconductor",
        "Vice",
    ),
}


def _knife_market_hash_names() -> list[str]:
    names: list[str] = []
    for knife in KNIFE_TYPES:
        names.append(f"{STAR} {knife}")
        for finish, wears in KNIFE_FINISH_WEAR_MAP.items():
            for wear in wears:
                names.append(f"{STAR} {knife} | {finish} ({wear})")
    return names


def _glove_market_hash_names() -> list[str]:
    names: list[str] = []
    for glove_type, skins in GLOVE_SKINS.items():
        for skin in skins:
            for wear in WEARS:
                names.append(f"{STAR} {glove_type} | {skin} ({wear})")
    return names


def full_knives_gloves_items() -> list[dict[str, Any]]:
    items: list[dict[str, Any]] = []
    for name in _knife_market_hash_names():
        items.append(
            {
                "label": name,
                "market_hash_name": name,
                "max_candidates": 1,
                "limit": 2,
                "include_bid_scan": False,
                "notes": "full knife universe",
            }
        )
    for name in _glove_market_hash_names():
        items.append(
            {
                "label": name,
                "market_hash_name": name,
                "max_candidates": 1,
                "limit": 2,
                "include_bid_scan": False,
                "notes": "full glove universe",
            }
        )
    return items


def full_knives_gloves_watchlist(settings: dict[str, Any] | None = None, extra_items: list[dict[str, Any]] | None = None) -> dict[str, Any]:
    merged_settings = {
        "top_n": 50,
        "scan_depth": 2,
        "min_net_profit_cny": 1000,
        "min_roi": 0.03,
        "include_bid_scan": False,
        "bid_hours": 4,
        "concurrency": 1,
    }
    if settings:
        merged_settings.update(settings)
    items = full_knives_gloves_items()
    if extra_items:
        items.extend(extra_items)
    return {
        "name": "full_knives_gloves",
        "description": "Programmatic full-market knife and glove universe.",
        "settings": merged_settings,
        "items": items,
        "universe_summary": {
            "knife_types": len(KNIFE_TYPES),
            "knife_finishes": len(KNIFE_FINISH_WEAR_MAP),
            "glove_types": len(GLOVE_SKINS),
            "glove_skins": sum(len(skins) for skins in GLOVE_SKINS.values()),
            "items": len(items),
        },
    }
