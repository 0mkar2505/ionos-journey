# Pokémon-Style Battle System Architecture

This document specifies the complete mechanics, layout, type matchups, movesets, and state machine for the Pokémon-style turn-based battle overhaul in **Iono's Journey**.

---

## 1. Visual Presentation & Layout (1024 x 576)

```
+-----------------------------------------------------------------------------+
|  [BOSS HUD]                                                                 |
|  SLOTH Lv.45 [SLOTH]                                                        |
|  HP [====================] 100%                                             |
|                                                     [BOSS SPRITE]           |
|                                                    (Elevated Dais)          |
|                                                                             |
|            [IONO SPRITE]                                                    |
|           (Lower-Left Dais)                     [PLAYER HUD]                |
|                                                 IONO  Lv.50                 |
|                                                 HP [===============   ] 85  |
+-----------------------------------------------------------------------------+
|  [TYPEWRITER DIALOGUE BOX]               |  [COMMAND / 2x2 MOVE GRID]       |
|  "What will IONO do?"                    |  [ FIGHT ]      [ RUNES / BAG ]  |
|                                          |  [ PRAY  ]      [ FLEE        ]  |
+-----------------------------------------------------------------------------+
```

### 1.1 Combatant Staging
* **Battle Dais**: Elliptical platforms beneath both sprites.
  * Player platform: Center `(240, 410)`.
  * Boss platform: Center `(780, 220)`.
* **Motion & Kinematics**:
  * Idle floating/breathing animation for sprites.
  * **Lunge Attack**: Attacker slides forward towards the opponent during an attack.
  * **Impact Recoil & Flash**: Defender flashes white with screen shake on hit.
  * **Floating Combat Numbers**: Animated text (`-45`, `CRIT -90!`, `SUPER EFFECTIVE!`, `MISS!`) drifting upward.

### 1.2 Dual Pokémon Stat Plinths
* **Boss Info Box (Top-Left)**:
  * Name, Sin Crest, Level (`Lv. 45 [WRATH]`).
  * Status Badge (`[BRN]`, `[SLP]`, `[PSN]`, `[CHM]`, `[STN]`).
  * Smooth Lerp HP Bar (Green > 50%, Yellow 20-50%, Red < 20% with pulse).
* **Player Info Box (Bottom-Right, above action panel)**:
  * Name (`IONO`), Level (`Lv. 50`).
  * Status Badge.
  * Numeric HP display (`HP: 85 / 100`).
  * Energy / AP Bar.

---

## 2. The 4-Move Battle System

Instead of simple Rock-Paper-Scissors, combatants select from **4 distinct moves**.
Each move has:
* `name`: Display name.
* `sin_type`: `PHYSICAL`, `ASTRAL`, `WRATH`, `SLOTH`, `GREED`, `GLUTTONY`, `LUST`, `PRIDE`, `ENVY`.
* `category`: `PHYSICAL`, `SPECIAL`, or `STATUS`.
* `power`: Base attack power (e.g., 40, 65, 85, 110).
* `accuracy`: Chance to hit (e.g., 100%, 90%, 80%).
* `pp` and `max_pp`: Resource points required per use.
* `priority`: Move speed bracket (e.g., +1 for Guard/Dodge).
* `description`: Explanatory tooltip displayed in the 2x2 move selector.
* `effect`: Secondary effect (burn, sleep/drowsy, poison, stat boost).

### 2.1 Iono's Core Moveset
1. **Crescent Slash**:
   * *Type*: Physical | *PWR*: 50 | *ACC*: 100% | *PP*: 20
   * *Desc*: A swift, reliable blade strike with elevated critical hit rate.
2. **Astral Nova**:
   * *Type*: Astral | *PWR*: 80 | *ACC*: 90% | *PP*: 10
   * *Desc*: Releases sacred stellar light. Deals super-effective damage to sinful entities.
3. **Aegis Guard**:
   * *Type*: Astral | *PWR*: 0 | *ACC*: 100% | *PP*: 10 | *Priority*: +1
   * *Desc*: Braces with a holy ward. Reduces incoming damage by 70% and blocks status effects.
4. **Soul Cleave**:
   * *Type*: Astral | *PWR*: 110 | *ACC*: 80% | *PP*: 5
   * *Desc*: A devastating high-risk heavy strike that channels pure spiritual force.

---

## 3. Sin-Affinity Type Interactions

Damage calculation features Pokémon-like effectiveness multipliers:
* **Super Effective (2.0x)**: Triggers `"It's super effective!"` with screen shake.
* **Neutral (1.0x)**: Standard damage.
* **Not Very Effective (0.5x)**: Triggers `"It's not very effective..."`.
* **Critical Hit (1.5x)**: 10% base chance (higher on keen moves).

### 3.1 Elemental Cycle
* **Astral** (Iono's Divine Light) is Super Effective against all Sins, but costs more PP.
* **Wrath** (Fire/Zeal) > **Sloth** (Ice/Apathy)
* **Sloth** (Ice/Calm) > **Wrath** (Fire/Rage)
* **Greed** (Gold/Earth) > **Gluttony** (Acid/Hunger)
* **Gluttony** (Poison/Acid) > **Lust** (Desire/Mind)
* **Lust** (Mind/Charm) > **Pride** (Ego/Will)
* **Pride** (Light/Ego) > **Envy** (Shadow/Malice)
* **Envy** (Shadow/Leech) > **Greed** (Gold/Wealth)

---

## 4. Turn Engine & Speed System

### 4.1 Speed-Based Sequencing
Round resolution follows:
1. **Player Selection**: Player selects Move, Rune, Pray, or Flee.
2. **AI Decision**: Boss AI evaluates player HP, its own HP, and available moves.
3. **Priority & Speed Check**:
   * Move Priority takes precedence (`priority = +1` moves first).
   * Otherwise, combatant with higher `SPD` acts first.
4. **Turn Execution Sequence**:
   * First Attacker lunges and triggers move animation / SFX.
   * Accuracy check & Damage calculation (Power, Defense, Type multiplier, Crit).
   * Defender takes damage with health bar lerp & floating numbers.
   * Check for Faint (if defender HP <= 0, battle ends immediately).
   * Second Attacker executes move (if not fainted or stunned).
   * End-of-turn status ticks (Burn damage, Poison damage).
   * Status duration decrements.
   * Return to Player Input.

---

## 5. Status Conditions
* **Burn [BRN]**: Takes 6% max HP damage every round; physical attack reduced by 25%.
* **Drowsy / Sleep [SLP]**: 50% chance to miss turns for 1–3 turns.
* **Poison [PSN]**: Takes 8% max HP damage every round.
* **Charmed [CHM]**: 50% chance of being unable to attack due to infatuation.
* **Vulnerable / Stun [STN]**: Takes 30% increased damage from all attacks for 1 round.
