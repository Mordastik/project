import json
import random
from dataclasses import dataclass
from typing import List, Optional, Dict


SUITS = ['S', 'H', 'D', 'C']          # Spades, Hearts, Diamonds, Clubs
RANKS = ['6', '7', '8', '9', '10', 'J', 'Q', 'K', 'A']


def load_rules(path: str = "rules.json") -> Dict:
    with open(path, "r", encoding="utf-8") as f:
        rules = json.load(f)
    rules.setdefault("hand_size", 6)
    rules.setdefault("max_additions", 5)
    rules.setdefault("max_table_attacks", 6)
    rules.setdefault("allow_add_only_matching_ranks", True)
    rules.setdefault("win_requires_empty_deck", True)

    # Динамічні правила
    rules.setdefault("dynamic_rules_enabled", True)
    rules.setdefault("rule_change_every_base_moves", random.randint(1, 8))

    return rules


@dataclass(frozen=True)
class Card:
    rank: str
    suit: str  # one of SUITS

    def code(self) -> str:
        return f"{self.rank}{self.suit}"  # e.g. "10S"

    def __str__(self) -> str:
        return self.code()


def rank_index(rank: str, order: List[str]) -> int:
    return order.index(rank)


def card_color(suit: str) -> str:
    # Hearts/Diamonds = red, Spades/Clubs = black
    return "red" if suit in ("H", "D") else "black"


class Game:
    """
    MVP "Дурак" 1v1: Player vs Bot.
    + Динамічні правила, які заміняють одне одне кожні N базових ходів
      (базовий хід = перша атака в раунді, підкидання не рахуємо).
    """

    # 4 взаємовиключні режими
    RULE_MODES = [
        ("NORMAL", "Звичайні правила"),
        ("TRUMP_WEAKEST", "Козир найслабший"),
        ("SPADE_ONLY_SPADE", "Піку б'є тільки піка"),
        ("REVERSE_STRENGTH", "Зворотні сили"),
        ("RED_BLACK", "Червоні та чорні"),
    ]

    def __init__(self, rules: Dict):
        self.rules = rules
        self.deck: List[Card] = self._make_deck()

        # ✅ Козир = нижня карта (остання добирається), але ми добираємо pop() з кінця,
        # тому "низ" колоди — це deck[0].
        self.trump_card: Card = self.deck[0]
        self.trump_suit: str = self.trump_card.suit

        self.player_hand: List[Card] = [self.deck.pop() for _ in range(self.rules["hand_size"])]
        self.bot_hand: List[Card] = [self.deck.pop() for _ in range(self.rules["hand_size"])]

        self.attacker: str = random.choice(["player", "bot"])  # хто атакує в цьому раунді
        self.phase: str = "attack"  # attack/defend
        self.round_over: bool = False

        self.table_attacks: List[Card] = []
        self.table_defenses: List[Optional[Card]] = []

        self.additions_used: int = 0  # скільки підкидань вже зробив атакуючий (після 1-ї карти)
        self.message: str = ""

        # --- Динамічні правила ---
        self.base_move_counter: int = 0  # рахуємо тільки першу атаку в раунді
        self.rule_mode: str = "NORMAL"
        self.rule_title: str = "Звичайні правила"
        self.rule_desc: str = ""
        self._apply_rule_mode("NORMAL", announce=False)

        # Якщо бот починає — одразу його перший хід
        if self.attacker == "bot":
            self._bot_start_attack()

    def _make_deck(self) -> List[Card]:
        d = [Card(r, s) for s in SUITS for r in RANKS]
        random.shuffle(d)
        return d

    def reload_rules(self, rules: Dict):
        self.rules = rules
        self.message = "✅ rules.json перезавантажено"

    # ---------- Правила / логіка биття ----------

    def _rank_order(self) -> List[str]:
        if self.rule_mode == "REVERSE_STRENGTH":
            return list(reversed(RANKS))  # A найслабша, 6 найсильніша
        return RANKS  # 6 найслабша, A найсильніша

    def can_beat(self, card: Card, target: Card) -> bool:
        order = self._rank_order()
        c_idx = rank_index(card.rank, order)
        t_idx = rank_index(target.rank, order)

        # 0) базове правило: треба бути "сильніше" за рангом
        stronger = c_idx > t_idx

        # RULE: Червоні/Чорні
        if self.rule_mode == "RED_BLACK":
            # Можна бити будь-яку карту свого кольору незалежно від масті (якщо сильніше)
            if card_color(card.suit) == card_color(target.suit):
                return stronger
            # якщо різні кольори — звичайне правило: або та ж масть, або козир
            if card.suit == target.suit and stronger:
                return True
            if card.suit == self.trump_suit and target.suit != self.trump_suit:
                return True
            return False

        # RULE: Піка б'є тільки піку
        if self.rule_mode == "SPADE_ONLY_SPADE":
            # якщо ціль — піка, то побити може ТІЛЬКИ піка (козир вже не ламає)
            if target.suit == "S" and card.suit != "S":
                return False
            # далі як у звичайних правилах
            if card.suit == target.suit and stronger:
                return True
            if card.suit == self.trump_suit and target.suit != self.trump_suit:
                return True
            return False

        # RULE: Козир найслабший
        if self.rule_mode == "TRUMP_WEAKEST":
            # будь-яка масть може бити козир (без вимоги масті), але по рангу повинна бути сильнішою
            if target.suit == self.trump_suit and card.suit != self.trump_suit:
                return stronger
            # козир НЕ має особливої сили — він працює як звичайна масть:
            if card.suit == target.suit and stronger:
                return True
            return False

        # RULE: NORMAL або REVERSE_STRENGTH (тільки порядок рангу змінено)
        if card.suit == target.suit and stronger:
            return True
        if card.suit == self.trump_suit and target.suit != self.trump_suit:
            return True
        return False

    # ---------- Ротація правил ----------

    def _apply_rule_mode(self, mode: str, announce: bool = True):
        self.rule_mode = mode
        # знайдемо назву
        title = next((t for m, t in self.RULE_MODES if m == mode), mode)
        self.rule_title = title
        if announce:
            self.message = f"🎲 НОВЕ ПРАВИЛО: {self.rule_title}"

    def _maybe_switch_rules_after_base_move(self):
        if not self.rules.get("dynamic_rules_enabled", True):
            return
        step = int(self.rules.get("rule_change_every_base_moves", 6))
        if step <= 0:
            return
        if self.base_move_counter > 0 and self.base_move_counter % step == 0:
            modes = [m for m, _ in self.RULE_MODES if m != self.rule_mode]
            # щоб інколи лишалось NORMAL — він теж у списку і може випадати
            new_mode = random.choice(modes)
            self._apply_rule_mode(new_mode, announce=True)

    def _count_base_move_if_first_attack(self):
        # базовий хід = перша атака в раунді (коли столу ще нема)
        self.base_move_counter += 1
        self._maybe_switch_rules_after_base_move()

    # ---------- Допоміжне ----------

    def table_ranks(self) -> set:
        ranks_ = {c.rank for c in self.table_attacks}
        ranks_ |= {c.rank for c in self.table_defenses if c is not None}
        return ranks_

    def attacker_hand(self) -> List[Card]:
        return self.player_hand if self.attacker == "player" else self.bot_hand

    def defender_hand(self) -> List[Card]:
        return self.bot_hand if self.attacker == "player" else self.player_hand

    def current_defender(self) -> str:
        return "bot" if self.attacker == "player" else "player"

    def can_add_card(self, card: Card) -> bool:
        if len(self.table_attacks) >= self.rules["max_table_attacks"]:
            return False
        if len(self.table_attacks) >= 1:
            if self.additions_used >= self.rules["max_additions"]:
                return False
        if self.rules["allow_add_only_matching_ranks"] and len(self.table_attacks) >= 1:
            if card.rank not in self.table_ranks():
                return False
        return True

    def can_defend_with(self, card: Card, attack_index: int) -> bool:
        if attack_index < 0 or attack_index >= len(self.table_attacks):
            return False
        if self.table_defenses[attack_index] is not None:
            return False
        target = self.table_attacks[attack_index]
        return self.can_beat(card, target)

    def _draw_phase(self):
        """Добір: ✅ спочатку атакуючий, потім оборонець."""
        n = self.rules["hand_size"]
        att_hand = self.attacker_hand()
        def_hand = self.defender_hand()
        while len(att_hand) < n and self.deck:
            att_hand.append(self.deck.pop())
        while len(def_hand) < n and self.deck:
            def_hand.append(self.deck.pop())

    def _end_round_defended(self):
        self.message = "✅ Відбито! Наступний раунд."
        self.table_attacks.clear()
        self.table_defenses.clear()
        self.additions_used = 0

        # ролі міняються
        self.attacker = self.current_defender()
        self.phase = "attack"
        self.round_over = False

        self._draw_phase()

        if self.attacker == "bot":
            self._bot_start_attack()

    def _end_round_defender_took(self):
        self.message = "📦 Оборонець взяв карти. Атакуючий ходить знову."
        defender = self.current_defender()
        def_hand = self.bot_hand if defender == "bot" else self.player_hand

        for i, a in enumerate(self.table_attacks):
            def_hand.append(a)
            if i < len(self.table_defenses) and self.table_defenses[i] is not None:
                def_hand.append(self.table_defenses[i])

        self.table_attacks.clear()
        self.table_defenses.clear()
        self.additions_used = 0

        self.phase = "attack"
        self.round_over = False

        self._draw_phase()

        if self.attacker == "bot":
            self._bot_start_attack()

    def winner(self) -> Optional[str]:
        if self.rules.get("win_requires_empty_deck", True):
            if self.deck:
                return None
        if len(self.player_hand) == 0:
            return "player"
        if len(self.bot_hand) == 0:
            return "bot"
        return None

    # ---------------- BOT ----------------

    def _bot_start_attack(self):
        if not self.bot_hand:
            return

        # ✅ базовий хід рахуємо тільки на початку раунду (перша атака)
        if len(self.table_attacks) == 0:
            self._count_base_move_if_first_attack()

        # найменша некозирна, інакше найменша козирна
        order = self._rank_order()
        non_trumps = [c for c in self.bot_hand if c.suit != self.trump_suit]
        if non_trumps:
            card = min(non_trumps, key=lambda c: rank_index(c.rank, order))
        else:
            card = min(self.bot_hand, key=lambda c: rank_index(c.rank, order))

        self.bot_hand.remove(card)
        self.table_attacks.append(card)
        self.table_defenses.append(None)

        self.phase = "defend"
        self.message = f"Бот атакує"

    def _bot_try_defend_last(self) -> bool:
        idx = len(self.table_attacks) - 1
        target = self.table_attacks[idx]
        candidates = [c for c in self.bot_hand if self.can_beat(c, target)]
        if not candidates:
            return False

        order = self._rank_order()
        candidates.sort(key=lambda c: (c.suit == self.trump_suit, rank_index(c.rank, order)))
        use = candidates[0]
        self.bot_hand.remove(use)
        self.table_defenses[idx] = use
        self.message = f"Бот відбився"
        return True

    def _bot_maybe_add(self):
        if self.attacker != "bot":
            return
        if self.phase != "defend":
            return
        candidates = [c for c in self.bot_hand if self.can_add_card(c)]
        if not candidates:
            return

        order = self._rank_order()
        candidates.sort(key=lambda c: (c.suit == self.trump_suit, rank_index(c.rank, order)))
        card = candidates[0]
        self.bot_hand.remove(card)
        self.table_attacks.append(card)
        self.table_defenses.append(None)
        if len(self.table_attacks) >= 2:
            self.additions_used += 1
        self.message = f"Бот підкинув"

    # ---------------- Player ----------------

    def player_attack_with(self, card: Card) -> bool:
        if self.attacker != "player" or self.phase != "attack":
            return False
        if card not in self.player_hand:
            return False
        if not self.can_add_card(card):
            self.message = "Не можна підкинути цю карту (правила/ліміт)."
            return False

        # ✅ якщо це перша атака раунду — рахуємо як базовий хід
        if len(self.table_attacks) == 0:
            self._count_base_move_if_first_attack()

        self.player_hand.remove(card)
        self.table_attacks.append(card)
        self.table_defenses.append(None)

        if len(self.table_attacks) >= 2:
            self.additions_used += 1

        self.phase = "defend"
        ok = self._bot_try_defend_last()
        if not ok:
            self.message = "Бот бере карти!"
            self._end_round_defender_took()
            return True

        self.phase = "attack"
        return True

    def player_defend_with(self, card: Card, attack_index: int) -> bool:
        if self.current_defender() != "player" or self.phase != "defend":
            return False
        if card not in self.player_hand:
            return False
        if not self.can_defend_with(card, attack_index):
            self.message = "Цією картою не можна побити."
            return False

        self.player_hand.remove(card)
        self.table_defenses[attack_index] = card
        self.message = f"Побито {self.table_attacks[attack_index].code()}"

        if all(d is not None for d in self.table_defenses):
            self._bot_maybe_add()
            if len(self.table_attacks) > len(self.table_defenses):
                self.phase = "defend"
                return True
            self._end_round_defended()
            return True

        return True

    def player_take(self):
        if self.current_defender() != "player" or self.phase != "defend":
            return
        self._end_round_defender_took()

    def player_end_attack(self):
        if self.attacker != "player" or self.phase != "attack":
            return
        if not self.table_attacks:
            return
        if any(d is None for d in self.table_defenses):
            self.message = "Не всі карти побиті."
            return
        self._end_round_defended()
