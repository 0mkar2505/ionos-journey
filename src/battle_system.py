"""
Pokémon-Style Battle System Engine & Data Models for Iono's Journey.

Provides:
- Move data models with PP, accuracy, type, category, secondary effects, and counter targets.
- Master Player Move Catalog (16 moves) with progression unlocking via Sin Runes.
- Full loadout management (equipping up to 4 custom moves for combat).
- Complete 4-move signature movesets for all 7 Sin Bosses.
- Sin-Affinity type chart & damage calculation with critical hits and effectiveness multipliers.
- Combatant battle statistics (HP, ATK, DEF, SP_ATK, SP_DEF, SPD).
- Status condition handlers (Burn, Sleep/Drowsy, Poison, Charm, Stun).
- Sin hierarchy relationships for in-game bestiary/guide.
"""

import copy
import random
from dataclasses import dataclass, field
from typing import Optional, Dict, List, Tuple


# ============================================================================
# 1. Type Definitions & Elemental Cycle
# ============================================================================

ELEMENT_PHYSICAL = "PHYSICAL"
ELEMENT_ASTRAL   = "ASTRAL"
ELEMENT_WRATH    = "WRATH"
ELEMENT_SLOTH    = "SLOTH"
ELEMENT_GREED    = "GREED"
ELEMENT_GLUTTONY = "GLUTTONY"
ELEMENT_LUST     = "LUST"
ELEMENT_PRIDE    = "PRIDE"
ELEMENT_ENVY     = "ENVY"

# Visual Theme Colors for Types (R, G, B)
TYPE_COLORS = {
    ELEMENT_PHYSICAL: (190, 190, 190),
    ELEMENT_ASTRAL:   (120, 220, 255),
    ELEMENT_WRATH:    (255, 60, 40),
    ELEMENT_SLOTH:    (90, 160, 240),
    ELEMENT_GREED:    (240, 200, 40),
    ELEMENT_GLUTTONY: (170, 70, 210),
    ELEMENT_LUST:     (250, 120, 190),
    ELEMENT_PRIDE:    (255, 230, 110),
    ELEMENT_ENVY:     (60, 210, 110),
}

# Thematic Sin Hierarchy Matchups:
# Astral beats all Sins.
# Sins counter each other in a thematic cycle.
TYPE_CHART: Dict[Tuple[str, str], float] = {
    # Astral (Holy Celestial Light) deals 2.0x Super-Effective against all sins!
    (ELEMENT_ASTRAL, ELEMENT_WRATH):    2.0,
    (ELEMENT_ASTRAL, ELEMENT_SLOTH):    2.0,
    (ELEMENT_ASTRAL, ELEMENT_GREED):    2.0,
    (ELEMENT_ASTRAL, ELEMENT_GLUTTONY): 2.0,
    (ELEMENT_ASTRAL, ELEMENT_LUST):     2.0,
    (ELEMENT_ASTRAL, ELEMENT_PRIDE):    2.0,
    (ELEMENT_ASTRAL, ELEMENT_ENVY):     2.0,

    # Wrath (Blazing Fire / Zeal) -> Melts frozen Sloth
    (ELEMENT_WRATH, ELEMENT_SLOTH):     2.0,
    (ELEMENT_WRATH, ELEMENT_LUST):      0.5,
    (ELEMENT_WRATH, ELEMENT_ENVY):      1.5,

    # Sloth (Sub-zero Glacial Calm) -> Chills boiling Wrath & Greed
    (ELEMENT_SLOTH, ELEMENT_WRATH):     2.0,
    (ELEMENT_SLOTH, ELEMENT_GREED):     2.0,
    (ELEMENT_SLOTH, ELEMENT_PRIDE):     0.5,

    # Greed (Earth / Heavy Gold) -> Solid gold cannot be eaten by Gluttony
    (ELEMENT_GREED, ELEMENT_GLUTTONY):  2.0,
    (ELEMENT_GREED, ELEMENT_SLOTH):     0.5,
    (ELEMENT_GREED, ELEMENT_ENVY):      1.5,

    # Gluttony (Acid / Toxic Slime) -> Dissolves Lust's mortal form
    (ELEMENT_GLUTTONY, ELEMENT_LUST):   2.0,
    (ELEMENT_GLUTTONY, ELEMENT_GREED):  0.5,
    (ELEMENT_GLUTTONY, ELEMENT_PRIDE):  1.5,

    # Lust (Mind / Seduction) -> Pierces Pride's vain hubris
    (ELEMENT_LUST, ELEMENT_PRIDE):      2.0,
    (ELEMENT_LUST, ELEMENT_ENVY):       0.5,
    (ELEMENT_LUST, ELEMENT_WRATH):      1.5,

    # Pride (Solar Radiance / Ego) -> Disdains Envy's bitter jealousy
    (ELEMENT_PRIDE, ELEMENT_ENVY):      2.0,
    (ELEMENT_PRIDE, ELEMENT_GLUTTONY):  0.5,
    (ELEMENT_PRIDE, ELEMENT_SLOTH):     1.5,

    # Envy (Shadow / Covetous Leech) -> Robs Greed's wealth blind
    (ELEMENT_ENVY, ELEMENT_GREED):      2.0,
    (ELEMENT_ENVY, ELEMENT_WRATH):      0.5,
    (ELEMENT_ENVY, ELEMENT_LUST):       1.5,
}

SIN_HIERARCHY_INFO = [
    {"source": "ASTRAL",   "target": "ALL SINS", "desc": "Divine Starlight pierces all sinful corruption."},
    {"source": "WRATH",    "target": "SLOTH",    "desc": "Burning zeal melts frozen apathy and torpor."},
    {"source": "SLOTH",    "target": "WRATH",    "desc": "Glacial calm chills and smothers fiery rage."},
    {"source": "GREED",    "target": "GLUTTONY", "desc": "Dense, unyielding gold chokes raw hunger."},
    {"source": "GLUTTONY", "target": "LUST",     "desc": "Primal consumption devours romantic illusions."},
    {"source": "LUST",     "target": "PRIDE",    "desc": "Beguiling desire shatters arrogant vanity."},
    {"source": "PRIDE",    "target": "ENVY",     "desc": "Supreme self-worth casts out petty jealousy."},
    {"source": "ENVY",     "target": "GREED",    "desc": "Covetous theft robs the hoarder blind."},
]

def get_type_effectiveness(move_type: str, target_type: str) -> float:
    """Returns the damage multiplier for a given move type against a target's element."""
    return TYPE_CHART.get((move_type.upper(), target_type.upper()), 1.0)


# ============================================================================
# 2. Move Data Model
# ============================================================================

@dataclass
class Move:
    id: str
    name: str
    sin_type: str
    category: str       # "PHYSICAL", "SPECIAL", or "STATUS"
    power: int
    accuracy: int       # 0 to 100 percentage
    pp: int
    max_pp: int
    priority: int = 0   # Higher executes first (+1 for Guard/Dodge)
    description: str = ""
    effect_type: Optional[str] = None    # "burn", "sleep", "poison", "charm", "stun", "guard", "heal", "buff_atk", "debuff_def"
    effect_chance: float = 0.0          # 0.0 to 1.0 probability
    crit_rate_bonus: float = 0.0        # Extra crit probability
    counter_target: str = ""            # Helpful advisory for which boss/sin this move counters

    def can_use(self) -> bool:
        return self.pp > 0

    def consume_pp(self):
        if self.pp > 0:
            self.pp -= 1

    def clone(self) -> "Move":
        return copy.deepcopy(self)


# ============================================================================
# 3. Master Player Move Catalog & Progression
# ============================================================================

MASTER_PLAYER_MOVES: Dict[str, Move] = {
    # --- Starter Moves (Unlocked from Beginning) ---
    "crescent_slash": Move(
        id="crescent_slash",
        name="Crescent Slash",
        sin_type=ELEMENT_PHYSICAL,
        category="PHYSICAL",
        power=55,
        accuracy=100,
        pp=25,
        max_pp=25,
        priority=0,
        crit_rate_bonus=0.15,
        description="A swift curved blade strike with a high critical-hit ratio.",
        counter_target="Neutral"
    ),
    "aegis_guard": Move(
        id="aegis_guard",
        name="Aegis Guard",
        sin_type=ELEMENT_ASTRAL,
        category="STATUS",
        power=0,
        accuracy=100,
        pp=12,
        max_pp=12,
        priority=1, # Always acts first!
        description="Braces with a holy ward. Slashes incoming damage by 70% and wards off status.",
        effect_type="guard",
        counter_target="All Attacks"
    ),

    # --- Unlocked by Sloth Rune ---
    "frost_lance": Move(
        id="frost_lance",
        name="Frost Lance",
        sin_type=ELEMENT_SLOTH,
        category="SPECIAL",
        power=70,
        accuracy=95,
        pp=15,
        max_pp=15,
        priority=0,
        description="Launches an icicle of pure apathy, chilling the target's speed.",
        effect_type="sleep",
        effect_chance=0.20,
        counter_target="WRATH & GREED"
    ),
    "chillbreaker": Move(
        id="chillbreaker",
        name="Chillbreaker",
        sin_type=ELEMENT_WRATH,
        category="PHYSICAL",
        power=80,
        accuracy=90,
        pp=12,
        max_pp=12,
        priority=0,
        description="A fiery counter-strike that shatters frozen torpor with searing force.",
        effect_type="burn",
        effect_chance=0.30,
        counter_target="SLOTH"
    ),

    # --- Unlocked by Greed Rune ---
    "midas_shatter": Move(
        id="midas_shatter",
        name="Midas Shatter",
        sin_type=ELEMENT_GREED,
        category="PHYSICAL",
        power=85,
        accuracy=90,
        pp=10,
        max_pp=10,
        priority=0,
        description="Transmutes the foe's armor to fragile gold and shatters it.",
        effect_type="stun",
        effect_chance=0.25,
        counter_target="GLUTTONY"
    ),
    "bounty_strike": Move(
        id="bounty_strike",
        name="Bounty Strike",
        sin_type=ELEMENT_GREED,
        category="PHYSICAL",
        power=65,
        accuracy=100,
        pp=15,
        max_pp=15,
        priority=0,
        description="A precise strike that siphons vitality and restores 30% of damage as HP.",
        effect_type="heal",
        counter_target="GREED & ENVY"
    ),

    # --- Unlocked by Gluttony Rune ---
    "heartrender": Move(
        id="heartrender",
        name="Heartrender",
        sin_type=ELEMENT_GLUTTONY,
        category="SPECIAL",
        power=85,
        accuracy=90,
        pp=10,
        max_pp=10,
        priority=0,
        description="Primal hunger that consumes emotional illusions and weakens resolve.",
        effect_type="poison",
        effect_chance=0.35,
        counter_target="LUST"
    ),
    "caustic_burst": Move(
        id="caustic_burst",
        name="Caustic Burst",
        sin_type=ELEMENT_GLUTTONY,
        category="SPECIAL",
        power=75,
        accuracy=95,
        pp=12,
        max_pp=12,
        priority=0,
        description="Sprays virulent bile that melts defensive armaments, lowering Defense.",
        effect_type="debuff_def",
        counter_target="LUST"
    ),

    # --- Unlocked by Lust Rune ---
    "sun_sovereign": Move(
        id="sun_sovereign",
        name="Sun Sovereign",
        sin_type=ELEMENT_LUST,
        category="SPECIAL",
        power=90,
        accuracy=90,
        pp=10,
        max_pp=10,
        priority=0,
        crit_rate_bonus=0.15,
        description="A piercing beam of hypnotic splendor that pierces haughty vanity.",
        effect_type="charm",
        effect_chance=0.40,
        counter_target="PRIDE"
    ),
    "alluring_veil": Move(
        id="alluring_veil",
        name="Alluring Veil",
        sin_type=ELEMENT_LUST,
        category="STATUS",
        power=0,
        accuracy=100,
        pp=8,
        max_pp=8,
        priority=1,
        description="Weaves an intoxicating shroud that charms the foe if they attempt an attack.",
        effect_type="charm",
        counter_target="All Sins"
    ),

    # --- Unlocked by Wrath Rune ---
    "astral_nova": Move(
        id="astral_nova",
        name="Astral Nova",
        sin_type=ELEMENT_ASTRAL,
        category="SPECIAL",
        power=95,
        accuracy=95,
        pp=8,
        max_pp=8,
        priority=0,
        description="Calls down pure celestial starlight. Deals 2.0x super-effective damage to ALL Sins.",
        effect_type="stun",
        effect_chance=0.25,
        counter_target="ALL SINS"
    ),
    "ignite_fury": Move(
        id="ignite_fury",
        name="Ignite Fury",
        sin_type=ELEMENT_WRATH,
        category="PHYSICAL",
        power=95,
        accuracy=85,
        pp=10,
        max_pp=10,
        priority=0,
        description="Ignites righteous rage. Inflicts heavy Fire damage and leaves a lingering Burn.",
        effect_type="burn",
        effect_chance=0.50,
        counter_target="SLOTH"
    ),

    # --- Unlocked by Pride Rune ---
    "shadow_eclipse": Move(
        id="shadow_eclipse",
        name="Shadow Eclipse",
        sin_type=ELEMENT_PRIDE,
        category="SPECIAL",
        power=100,
        accuracy=90,
        pp=8,
        max_pp=8,
        priority=0,
        description="Brims with radiant confidence that blinds shadow stalkers.",
        effect_type="buff_atk",
        counter_target="ENVY"
    ),
    "hubris_breaker": Move(
        id="hubris_breaker",
        name="Hubris Breaker",
        sin_type=ELEMENT_PHYSICAL,
        category="PHYSICAL",
        power=105,
        accuracy=85,
        pp=6,
        max_pp=6,
        priority=0,
        crit_rate_bonus=0.20,
        description="A brutal downward cleave that crushes defensive stances.",
        counter_target="ENVY & BOSSES"
    ),

    # --- Unlocked by Envy Rune ---
    "soul_cleave": Move(
        id="soul_cleave",
        name="Soul Cleave",
        sin_type=ELEMENT_ASTRAL,
        category="PHYSICAL",
        power=120,
        accuracy=85,
        pp=5,
        max_pp=5,
        priority=0,
        description="The ultimate pinnacle heavy strike, cleaving body and soul simultaneously.",
        counter_target="ALL SINS"
    ),
    "abyssal_mirror": Move(
        id="abyssal_mirror",
        name="Abyssal Mirror",
        sin_type=ELEMENT_ENVY,
        category="SPECIAL",
        power=80,
        accuracy=100,
        pp=6,
        max_pp=6,
        priority=0,
        description="Reflects the foe's strength back onto them, draining 25% of their current HP.",
        effect_type="heal",
        counter_target="GREED & PRIDE"
    ),
}

# Mapping: Rune ID -> List of unlocked move IDs
RUNE_TO_UNLOCKED_MOVES: Dict[str, List[str]] = {
    "rune_sloth":    ["frost_lance", "chillbreaker"],
    "rune_greed":    ["midas_shatter", "bounty_strike"],
    "rune_gluttony": ["heartrender", "caustic_burst"],
    "rune_lust":     ["sun_sovereign", "alluring_veil"],
    "rune_wrath":    ["astral_nova", "ignite_fury"],
    "rune_pride":    ["shadow_eclipse", "hubris_breaker"],
    "rune_envy":     ["soul_cleave", "abyssal_mirror"],
}

DEFAULT_STARTER_MOVES = ["crescent_slash", "aegis_guard"]


def get_unlocked_move_ids(saved_state: Optional[dict]) -> List[str]:
    """Returns all move IDs unlocked for the player according to save file runes."""
    unlocked = list(DEFAULT_STARTER_MOVES)
    if not saved_state:
        return unlocked

    # Check runes collected
    runes = saved_state.get("runes", [])
    if isinstance(runes, list):
        for r in runes:
            rid = (r.get("id") or "").lower()
            if rid in RUNE_TO_UNLOCKED_MOVES:
                for mid in RUNE_TO_UNLOCKED_MOVES[rid]:
                    if mid not in unlocked and mid in MASTER_PLAYER_MOVES:
                        unlocked.append(mid)

    # Backward compatibility: also check explicit unlocked_moves if stored
    extra = saved_state.get("unlocked_moves", [])
    if isinstance(extra, list):
        for mid in extra:
            if mid not in unlocked and mid in MASTER_PLAYER_MOVES:
                unlocked.append(mid)

    return unlocked


def get_equipped_move_ids(saved_state: Optional[dict]) -> List[str]:
    """Returns the player's 4 active battle move IDs."""
    unlocked = get_unlocked_move_ids(saved_state)
    if not saved_state:
        return unlocked[:4]

    stored = saved_state.get("equipped_moves")
    if isinstance(stored, list) and stored:
        # Filter to only moves that are actually unlocked and exist
        valid = [mid for mid in stored if mid in unlocked and mid in MASTER_PLAYER_MOVES]
        if valid:
            # Fill up to 4 if possible
            for mid in unlocked:
                if len(valid) >= 4:
                    break
                if mid not in valid:
                    valid.append(mid)
            return valid[:4]

    # Fallback to first up to 4 unlocked moves
    return unlocked[:4]


def save_equipped_moves(save_slot: int, equipped_ids: List[str]) -> bool:
    """Saves player's custom 4-move loadout to the active save slot."""
    try:
        from .SaveRoom import load_local_slot, save_local_slot
        saved = load_local_slot(save_slot) or {}
        saved["equipped_moves"] = list(equipped_ids[:4])
        save_local_slot(save_slot, saved)
        return True
    except Exception:
        return False


def create_player_moves_for_save(saved_state: Optional[dict]) -> List[Move]:
    """Instantiates active Move objects for combat from save data."""
    equipped_ids = get_equipped_move_ids(saved_state)
    moves = []
    for mid in equipped_ids:
        if mid in MASTER_PLAYER_MOVES:
            moves.append(MASTER_PLAYER_MOVES[mid].clone())
    if not moves:
        moves = [MASTER_PLAYER_MOVES["crescent_slash"].clone(), MASTER_PLAYER_MOVES["aegis_guard"].clone()]
    return moves


# ============================================================================
# 4. Status Conditions
# ============================================================================

STATUS_NONE   = None
STATUS_BURN   = "BRN"   # Wrath: 6% HP loss/turn, physical attack reduced by 25%
STATUS_SLEEP  = "SLP"   # Sloth: 50% chance to lose turn for 1-3 turns
STATUS_POISON = "PSN"   # Gluttony: 8% HP loss/turn
STATUS_CHARM  = "CHM"   # Lust: 50% chance to be infatuated and fail attack
STATUS_STUN   = "STN"   # Pride/Greed: Takes 30% bonus damage for 1 turn

STATUS_COLORS = {
    STATUS_BURN:   (255, 90, 40),
    STATUS_SLEEP:  (100, 160, 255),
    STATUS_POISON: (190, 70, 220),
    STATUS_CHARM:  (255, 110, 190),
    STATUS_STUN:   (255, 220, 60),
}


# ============================================================================
# 5. Battle Actor Stats & Model
# ============================================================================

class BattleActor:
    """Encapsulates an active combatant (Player or Boss) with full RPG stats."""

    def __init__(self, name: str, element: str, level: int,
                 hp: int, max_hp: int,
                 atk: int, defense: int, sp_atk: int, sp_def: int, spd: int,
                 moves: List[Move]):
        self.name = name
        self.element = element
        self.level = level
        self.max_hp = int(max_hp)
        self.hp = int(min(hp, max_hp))
        self.display_hp = float(self.hp) # Lerped smoothly for visual HUD

        # Core RPG Stats
        self.atk = atk
        self.defense = defense
        self.sp_atk = sp_atk
        self.sp_def = sp_def
        self.spd = spd

        # Battle Moveset
        self.moves = moves

        # Status & Buff state
        self.status: Optional[str] = None
        self.status_duration: int = 0
        self.is_guarding: bool = False
        self.atk_stage: int = 0
        self.def_stage: int = 0
        self.spd_stage: int = 0

    @property
    def is_fainted(self) -> bool:
        return self.hp <= 0

    def take_damage(self, amount: int) -> int:
        amt = max(1, int(amount))
        if self.is_guarding:
            amt = max(1, int(amt * 0.30)) # Aegis Guard blocks 70%
        if self.status == STATUS_STUN:
            amt = int(amt * 1.30)        # Stunned targets take 30% extra damage
        self.hp = max(0, self.hp - amt)
        return amt

    def heal(self, amount: int) -> int:
        amt = max(0, int(amount))
        healed = min(amt, self.max_hp - self.hp)
        self.hp += healed
        return healed

    def apply_status(self, status: str, duration: int = 3) -> bool:
        if self.is_guarding:
            return False # Guard protects against status conditions
        if self.status is not None:
            return False # Already afflicted
        self.status = status
        self.status_duration = duration
        return True

    def update_lerp_hp(self, speed: float = 0.08):
        """Smoothly lerps display_hp toward real hp for Pokémon-style animated bars."""
        diff = self.hp - self.display_hp
        if abs(diff) < 0.2:
            self.display_hp = float(self.hp)
        else:
            self.display_hp += diff * speed

    def get_effective_stat(self, stat_name: str) -> int:
        base = getattr(self, stat_name, 50)
        stage = getattr(self, f"{stat_name[:3]}_stage", 0)
        mult = 1.0
        if stage > 0:
            mult = (2 + stage) / 2.0
        elif stage < 0:
            mult = 2.0 / (2 - stage)

        val = int(base * mult)
        # Burn lowers physical attack by 25%
        if stat_name == "atk" and self.status == STATUS_BURN:
            val = int(val * 0.75)
        return max(1, val)


# ============================================================================
# 6. Damage Calculation & Battle Simulation
# ============================================================================

@dataclass
class DamageResult:
    damage: int
    is_crit: bool
    multiplier: float
    is_miss: bool
    status_applied: Optional[str] = None
    healed: int = 0
    message: str = ""


def calculate_attack(attacker: BattleActor, defender: BattleActor, move: Move) -> DamageResult:
    """
    Executes a move attack calculation adhering to Pokémon damage formulas:
    - Accuracy check
    - Category check (Physical vs Special vs Status)
    - Critical hit roll
    - Type effectiveness multiplier
    - Random damage variance (85% to 100%)
    """
    # 1. Accuracy Check
    if move.accuracy < 100:
        roll = random.randint(1, 100)
        if roll > move.accuracy:
            return DamageResult(damage=0, is_crit=False, multiplier=1.0, is_miss=True,
                                message=f"{attacker.name}'s {move.name} missed!")

    # 2. Status Category Moves (e.g. Guard, Buff, Heal)
    if move.category == "STATUS":
        healed_amt = 0
        applied_status = None
        msg = f"{attacker.name} used {move.name}!"

        if move.effect_type == "guard":
            attacker.is_guarding = True
            msg = f"{attacker.name} raised an impenetrable {move.name}!"
        elif move.effect_type == "heal":
            healed_amt = attacker.heal(int(attacker.max_hp * 0.35))
            msg = f"{attacker.name} recovered {healed_amt} HP!"
        elif move.effect_type in (STATUS_BURN, STATUS_SLEEP, STATUS_POISON, STATUS_CHARM, STATUS_STUN):
            if defender.apply_status(move.effect_type, duration=3):
                applied_status = move.effect_type
                cond_name = {"BRN": "burned", "SLP": "drowsy and fell asleep",
                             "PSN": "poisoned", "CHM": "infatuated", "STN": "stunned"}.get(applied_status, "afflicted")
                msg = f"{defender.name} was {cond_name}!"
            else:
                msg = f"{defender.name} resisted the effect!"
        elif move.effect_type == "buff_atk":
            attacker.atk_stage = min(3, attacker.atk_stage + 1)
            msg = f"{attacker.name}'s Attack rose sharply!"
        elif move.effect_type == "debuff_def":
            defender.def_stage = max(-3, defender.def_stage - 1)
            msg = f"{defender.name}'s Defense plummeted!"

        return DamageResult(damage=0, is_crit=False, multiplier=1.0, is_miss=False,
                            status_applied=applied_status, healed=healed_amt, message=msg)

    # 3. Offense vs Defense Stats
    if move.category == "PHYSICAL":
        a_stat = attacker.get_effective_stat("atk")
        d_stat = defender.get_effective_stat("defense")
    else: # SPECIAL
        a_stat = attacker.get_effective_stat("sp_atk")
        d_stat = defender.get_effective_stat("sp_def")

    # 4. Critical Hit Roll (Base 8% + Move bonus)
    crit_threshold = 0.08 + move.crit_rate_bonus
    is_crit = random.random() < crit_threshold
    crit_mult = 1.5 if is_crit else 1.0

    # 5. Type Effectiveness
    multiplier = get_type_effectiveness(move.sin_type, defender.element)

    # 6. Pokémon Standard Damage Formula:
    level_factor = (2.0 * attacker.level / 5.0) + 2.0
    base_dmg = ((level_factor * move.power * (a_stat / max(1.0, float(d_stat)))) / 50.0) + 2.0
    random_factor = random.uniform(0.88, 1.04)
    final_damage = int(base_dmg * multiplier * crit_mult * random_factor)
    actual_dmg = defender.take_damage(final_damage)

    # 7. Secondary Status Application Check
    applied_status = None
    if move.effect_type and move.effect_chance > 0:
        if random.random() < move.effect_chance:
            if defender.apply_status(move.effect_type, duration=3):
                applied_status = move.effect_type

    # 8. Compose Narrative Feedback Message
    msg = f"{attacker.name} used {move.name}!"
    if is_crit:
        msg += " A critical hit!"
    if multiplier >= 1.5:
        msg += " It's super effective!"
    elif multiplier <= 0.6:
        msg += " It's not very effective..."

    return DamageResult(damage=actual_dmg, is_crit=is_crit, multiplier=multiplier,
                        is_miss=False, status_applied=applied_status, message=msg)


# ============================================================================
# 7. Boss Moveset & Actor Factory
# ============================================================================

def create_player_moves() -> List[Move]:
    """Default fallback starter moves for Iono."""
    return [MASTER_PLAYER_MOVES["crescent_slash"].clone(),
            MASTER_PLAYER_MOVES["aegis_guard"].clone()]


def create_boss_moves(boss_name: str) -> List[Move]:
    """Generates unique, thematic 4-move signature sets for each Sin Boss."""
    b = boss_name.strip().capitalize()

    if b == "Sloth":
        return [
            Move("drowsy_mist", "Drowsy Mist", ELEMENT_SLOTH, "STATUS", 0, 90, 10, 10,
                 description="Exhales a chilled fog that induces deep slumber.",
                 effect_type=STATUS_SLEEP, effect_chance=0.85),
            Move("glacial_slam", "Glacial Slam", ELEMENT_SLOTH, "PHYSICAL", 65, 95, 15, 15,
                 description="Bears down with frozen weight.", effect_type=STATUS_SLEEP, effect_chance=0.25),
            Move("deep_yawn", "Deep Yawn", ELEMENT_SLOTH, "STATUS", 0, 100, 8, 8,
                 description="Yawns heavily and restores 35% of maximum vitality.", effect_type="heal"),
            Move("numbing_cold", "Numbing Cold", ELEMENT_SLOTH, "SPECIAL", 85, 85, 8, 8,
                 description="Freezes the air with absolute zero apathy.", crit_rate_bonus=0.10),
        ]

    elif b == "Greed":
        return [
            Move("gold_shower", "Gold Shower", ELEMENT_GREED, "PHYSICAL", 60, 100, 20, 20,
                 description="Hurls a torrent of razor-sharp golden coins."),
            Move("midas_touch", "Midas Touch", ELEMENT_GREED, "SPECIAL", 85, 90, 10, 10,
                 description="Attempts to transfigure the opponent into gold.",
                 effect_type=STATUS_STUN, effect_chance=0.30),
            Move("coin_siphon", "Coin Siphon", ELEMENT_GREED, "SPECIAL", 50, 100, 12, 12,
                 description="Steals life essence and converts it into health.", effect_type="heal"),
            Move("bribe_strike", "Bribe Strike", ELEMENT_GREED, "PHYSICAL", 95, 85, 8, 8,
                 description="An overwhelming mercenary assault funded by sheer avarice."),
        ]

    elif b == "Gluttony":
        return [
            Move("toxic_belch", "Toxic Belch", ELEMENT_GLUTTONY, "SPECIAL", 65, 95, 15, 15,
                 description="Vomits corrosive acid that burns and poisons the target.",
                 effect_type=STATUS_POISON, effect_chance=0.75),
            Move("devour", "Devour", ELEMENT_GLUTTONY, "PHYSICAL", 80, 85, 10, 10,
                 description="Chomps down greedily to swallow the foe.", effect_type="heal"),
            Move("slime_quake", "Slime Quake", ELEMENT_GLUTTONY, "PHYSICAL", 90, 85, 8, 8,
                 description="Slams its grotesque bulk into the ground, shaking the arena."),
            Move("acid_melt", "Acid Melt", ELEMENT_GLUTTONY, "STATUS", 0, 100, 10, 10,
                 description="Corrodes the opponent's protective armor, lowering Defense.", effect_type="debuff_def"),
        ]

    elif b == "Lust":
        return [
            Move("alluring_gaze", "Alluring Gaze", ELEMENT_LUST, "STATUS", 0, 95, 12, 12,
                 description="An intoxicating glance that enchants the heart.",
                 effect_type=STATUS_CHARM, effect_chance=0.90),
            Move("heart_pierce", "Heart Pierce", ELEMENT_LUST, "SPECIAL", 70, 95, 15, 15,
                 description="Shoots spectral crystal arrows straight through the heart.", crit_rate_bonus=0.15),
            Move("sweet_kiss", "Sweet Kiss", ELEMENT_LUST, "SPECIAL", 85, 90, 10, 10,
                 description="Drains spiritual energy with a beguiling embrace.", effect_type="heal"),
            Move("lash_of_passion", "Lash of Passion", ELEMENT_LUST, "PHYSICAL", 95, 85, 8, 8,
                 description="A vicious, stinging whip crack born of tempestuous desire."),
        ]

    elif b == "Wrath":
        return [
            Move("infernal_cleave", "Infernal Cleave", ELEMENT_WRATH, "PHYSICAL", 80, 95, 15, 15,
                 description="Slashes with a blade enveloped in crimson hellfire.",
                 effect_type=STATUS_BURN, effect_chance=0.50),
            Move("rage_burst", "Rage Burst", ELEMENT_WRATH, "SPECIAL", 85, 90, 10, 10,
                 description="Detonates molten fury across the entire battlefield."),
            Move("war_cry", "War Cry", ELEMENT_WRATH, "STATUS", 0, 100, 10, 10,
                 description="Bellows a deafening battle roar, boosting Attack power.", effect_type="buff_atk"),
            Move("cataclysm", "Cataclysm", ELEMENT_WRATH, "PHYSICAL", 120, 75, 5, 5,
                 description="An apocalyptic fury strike capable of pulverizing mountains.", crit_rate_bonus=0.20),
        ]

    elif b == "Pride":
        return [
            Move("solar_radiance", "Solar Radiance", ELEMENT_PRIDE, "SPECIAL", 75, 95, 15, 15,
                 description="Blinds with the unbearable splendor of divine arrogance."),
            Move("hubris_smite", "Hubris Smite", ELEMENT_PRIDE, "PHYSICAL", 85, 90, 10, 10,
                 description="Strikes down insolent challengers with an adamantine scepter.",
                 effect_type=STATUS_STUN, effect_chance=0.35),
            Move("royal_decree", "Royal Decree", ELEMENT_PRIDE, "STATUS", 0, 100, 8, 8,
                 description="Proclaims superiority, rallying strength and sharpening focus.", effect_type="buff_atk"),
            Move("divine_execution", "Divine Execution", ELEMENT_PRIDE, "PHYSICAL", 110, 85, 6, 6,
                 description="Pronounces judgment upon unworthy mortals with absolute finality.", crit_rate_bonus=0.25),
        ]

    else: # Envy (Default)
        return [
            Move("shadow_leech", "Shadow Leech", ELEMENT_ENVY, "SPECIAL", 65, 100, 15, 15,
                 description="Siphons vitality out of jealousy, healing Envy.", effect_type="heal"),
            Move("spiteful_lash", "Spiteful Lash", ELEMENT_ENVY, "PHYSICAL", 80, 95, 12, 12,
                 description="Strikes with bitter resentment that pierces defenses.", crit_rate_bonus=0.15),
            Move("gloom_mist", "Gloom Mist", ELEMENT_ENVY, "STATUS", 0, 95, 10, 10,
                 description="Spreads toxic envy that clouds vision and weakens will.", effect_type="debuff_def"),
            Move("abyssal_mirror", "Abyssal Mirror", ELEMENT_ENVY, "SPECIAL", 100, 85, 6, 6,
                 description="Reflects the foe's darkest insecurities into destructive shadow bolts."),
        ]


def create_battle_actor_for_boss(boss_name: str, boss_hp: int, max_hp: int) -> BattleActor:
    """Instantiates a fully statted BattleActor for any given boss."""
    b = boss_name.strip().capitalize()
    moves = create_boss_moves(b)

    stat_profiles = {
        "Sloth":    {"elem": ELEMENT_SLOTH,    "lvl": 42, "atk": 55, "def": 75, "sp_atk": 65, "sp_def": 70, "spd": 28},
        "Greed":    {"elem": ELEMENT_GREED,    "lvl": 44, "atk": 68, "def": 60, "sp_atk": 70, "sp_def": 55, "spd": 58},
        "Gluttony": {"elem": ELEMENT_GLUTTONY, "lvl": 46, "atk": 72, "def": 50, "sp_atk": 60, "sp_def": 65, "spd": 35},
        "Lust":     {"elem": ELEMENT_LUST,     "lvl": 48, "atk": 58, "def": 50, "sp_atk": 82, "sp_def": 60, "spd": 78},
        "Wrath":    {"elem": ELEMENT_WRATH,    "lvl": 50, "atk": 90, "def": 65, "sp_atk": 75, "sp_def": 50, "spd": 68},
        "Pride":    {"elem": ELEMENT_PRIDE,    "lvl": 52, "atk": 85, "def": 75, "sp_atk": 85, "sp_def": 75, "spd": 62},
        "Envy":     {"elem": ELEMENT_ENVY,     "lvl": 55, "atk": 75, "def": 60, "sp_atk": 88, "sp_def": 70, "spd": 82},
    }

    prof = stat_profiles.get(b, {"elem": ELEMENT_ENVY, "lvl": 50, "atk": 70, "def": 60, "sp_atk": 70, "sp_def": 60, "spd": 60})

    return BattleActor(
        name=b,
        element=prof["elem"],
        level=prof["lvl"],
        hp=boss_hp,
        max_hp=max_hp,
        atk=prof["atk"],
        defense=prof["def"],
        sp_atk=prof["sp_atk"],
        sp_def=prof["sp_def"],
        spd=prof["spd"],
        moves=moves
    )


def create_battle_actor_for_player(player_name: str, cur_hp: int, max_hp: int, saved_state: Optional[dict] = None) -> BattleActor:
    """Instantiates a fully statted BattleActor for Iono with their customized 4 moves."""
    moves = create_player_moves_for_save(saved_state)
    return BattleActor(
        name=player_name or "Iono",
        element=ELEMENT_ASTRAL,
        level=50,
        hp=cur_hp,
        max_hp=max_hp,
        atk=68,
        defense=58,
        sp_atk=72,
        sp_def=62,
        spd=64,
        moves=moves
    )
