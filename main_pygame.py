import os
import sys
import time
import pygame

from game_logic import Game, Card, load_rules

SUIT_SYMBOLS = {"S": "♠", "H": "♥", "D": "♦", "C": "♣"}

# ---------- Налаштування UI ----------
W, H = 1280, 760
FPS = 60

CARD_W, CARD_H = 96, 140
BASE_GAP = 14
MARGIN_X = 30

BG = (28, 90, 60)
PANEL = (20, 60, 40)
WHITE = (240, 240, 240)
BLACK = (10, 10, 10)
YELLOW = (240, 210, 70)
RED = (220, 80, 80)

ASSETS_DIR = "assets"
CARDS_DIR = os.path.join(ASSETS_DIR, "cards")
BACK_PATH = os.path.join(ASSETS_DIR, "back.png")

# ---------- ЗВУКИ ----------
MUSIC_PATH_MP3 = os.path.join(ASSETS_DIR, "music", "bg.mp3")
MUSIC_PATH_OGG = os.path.join(ASSETS_DIR, "music", "bg.ogg")
SFX_CARD_PATH = os.path.join(ASSETS_DIR, "sfx", "card.wav")
SFX_RULE_PATH = os.path.join(ASSETS_DIR, "sfx", "rule.wav")


def scale_smooth(img, w, h):
    return pygame.transform.smoothscale(img, (w, h))


def safe_load_sound(path: str):
    try:
        if os.path.exists(path):
            return pygame.mixer.Sound(path)
    except Exception as e:
        print(f"⚠️ SFX load failed ({path}): {e}")
    return None


def safe_start_music():
    """
    Надійний старт: спочатку OGG, потім MP3.
    Якщо mp3 зіпсований — код не впаде, просто буде без музики.
    """
    candidates = []
    if os.path.exists(MUSIC_PATH_OGG):
        candidates.append(MUSIC_PATH_OGG)
    if os.path.exists(MUSIC_PATH_MP3):
        candidates.append(MUSIC_PATH_MP3)

    if not candidates:
        print("⚠️ Music file not found. Put bg.ogg or bg.mp3 into assets/music/")
        return

    for path in candidates:
        try:
            pygame.mixer.music.load(path)
            pygame.mixer.music.set_volume(0.35)
            pygame.mixer.music.play(-1)
            print(f"✅ Music started: {path}")
            return
        except pygame.error as e:
            print(f"⚠️ Music load failed ({path}): {e}")
        except Exception as e:
            print(f"⚠️ Music start failed ({path}): {e}")

    print("⚠️ Music was not started. (Probably wrong format / broken file.)")


class CardImages:
    def __init__(self):
        self.cache = {}
        self.back = None

    def load(self):
        if os.path.exists(BACK_PATH):
            self.back = scale_smooth(pygame.image.load(BACK_PATH).convert_alpha(), CARD_W, CARD_H)
        else:
            self.back = None

    def get(self, card_code: str):
        if card_code in self.cache:
            return self.cache[card_code]
        path = os.path.join(CARDS_DIR, f"{card_code}.png")
        if os.path.exists(path):
            img = pygame.image.load(path).convert_alpha()
            img = scale_smooth(img, CARD_W, CARD_H)
            self.cache[card_code] = img
            return img
        self.cache[card_code] = None
        return None


def draw_text(screen, text, x, y, font, color=WHITE):
    surf = font.render(text, True, color)
    screen.blit(surf, (x, y))


def rect_button(screen, rect, text, font, bg=(40, 120, 80), fg=WHITE):
    pygame.draw.rect(screen, bg, rect, border_radius=10)
    pygame.draw.rect(screen, (0, 0, 0), rect, width=2, border_radius=10)
    label = font.render(text, True, fg)
    lx = rect.x + (rect.w - label.get_width()) // 2
    ly = rect.y + (rect.h - label.get_height()) // 2
    screen.blit(label, (lx, ly))


def hand_layout(cards_count, y, center_x, available_w):
    rects = []
    if cards_count <= 0:
        return rects

    max_w = available_w
    if cards_count == 1:
        start_x = center_x - CARD_W // 2
        rects.append(pygame.Rect(start_x, y, CARD_W, CARD_H))
        return rects

    desired_step = CARD_W + BASE_GAP
    desired_total = CARD_W + desired_step * (cards_count - 1)

    if desired_total > max_w:
        step = (max_w - CARD_W) / (cards_count - 1)
        step = max(18, step)  # мін. крок (карти накладаються)
    else:
        step = desired_step

    total = CARD_W + step * (cards_count - 1)
    start_x = center_x - total / 2

    for i in range(cards_count):
        x = int(start_x + i * step)
        rects.append(pygame.Rect(x, y, CARD_W, CARD_H))
    return rects


# ================== АНІМАЦІЇ (варіант A) ==================

class Anim:
    """
    Проста анімація: картинка рухається з A в B лінійно.
    """
    def __init__(self, surf, start_pos, end_pos, duration=0.22):
        self.surf = surf
        self.sx, self.sy = start_pos
        self.ex, self.ey = end_pos
        self.duration = max(0.05, float(duration))
        self.t0 = time.time()

    def progress(self):
        t = (time.time() - self.t0) / self.duration
        if t < 0:
            t = 0
        if t > 1:
            t = 1
        return t

    def alive(self):
        return self.progress() < 1.0

    def draw(self, screen):
        t = self.progress()
        x = self.sx + (self.ex - self.sx) * t
        y = self.sy + (self.ey - self.sy) * t
        screen.blit(self.surf, (int(x), int(y)))


def rect_center_topleft(r: pygame.Rect):
    return (r.x, r.y)


def make_card_surface(imgs: CardImages, card: Card, fallback_text=False, font=None):
    img = imgs.get(card.code())
    if img:
        return img
    # fallback: біла картка з кодом
    surf = pygame.Surface((CARD_W, CARD_H), pygame.SRCALPHA)
    pygame.draw.rect(surf, (240, 240, 240), pygame.Rect(0, 0, CARD_W, CARD_H), border_radius=10)
    pygame.draw.rect(surf, (0, 0, 0), pygame.Rect(0, 0, CARD_W, CARD_H), width=2, border_radius=10)
    if fallback_text and font:
        txt = card.code()
        t = font.render(txt, True, (0, 0, 0))
        surf.blit(t, (10, 10))
    return surf


# ================== ДОПОМІЖНІ ПЛОЩИНИ ==================

def get_deck_pos():
    # де "лежить" колода (для анімації добору)
    return (30, 130)

def get_discard_pos():
    # куди "скидаються" карти
    return (W - 150, H//2 - 60)

def table_attack_rect(i):
    base_x = W // 2 - 260
    base_y = H // 2 - 95
    return pygame.Rect(base_x + i * (CARD_W + 28), base_y, CARD_W, CARD_H)

def table_def_rect(i):
    a = table_attack_rect(i)
    return pygame.Rect(a.x, a.y - 46, CARD_W, CARD_H)

def bot_hand_area():
    # старт анімацій для бота (приблизно з центра "руки бота")
    return (W//2 - CARD_W//2, 100)

def player_hand_area(hand_y):
    return (W//2 - CARD_W//2, hand_y)


# ================== MAIN ==================

def main():
    pygame.init()
    pygame.mixer.init(frequency=44100, size=-16, channels=2, buffer=512)

    # --- звуки ---
    sfx_card = safe_load_sound(SFX_CARD_PATH)
    sfx_rule = safe_load_sound(SFX_RULE_PATH)
    if sfx_card:
        sfx_card.set_volume(0.7)
    if sfx_rule:
        sfx_rule.set_volume(0.9)

    safe_start_music()

    screen = pygame.display.set_mode((W, H))
    pygame.display.set_caption("Durak (MVP) — sounds + animations")
    clock = pygame.time.Clock()

    font = pygame.font.SysFont("arial", 20)
    font_big = pygame.font.SysFont("arial", 26, bold=True)

    imgs = CardImages()
    imgs.load()

    bottom_bar_h = 110
    take_btn = pygame.Rect(30, H - 70, 160, 52)
    end_btn  = pygame.Rect(205, H - 70, 230, 52)

    def play_card():
        if sfx_card:
            try: sfx_card.play()
            except Exception: pass

    def play_rule():
        if sfx_rule:
            try: sfx_rule.play()
            except Exception: pass

    # --------- ФУНКЦІЯ СКИДАННЯ/ПЕРЕЗАПУСКУ ГРИ ----------
    def new_game():
        rules = load_rules("rules.json")
        g = Game(rules)
        return g

    game = new_game()

    selected_attack_index = None

    # для звуків/порівнянь
    last_message = ""
    last_rule_title = getattr(game, "rule_title", "")

    # --------- АНІМАЦІЇ ----------
    anims: list[Anim] = []
    # список карт, які тимчасово "ховаємо", поки летить анімація
    hide_on_table_attacks = set()   # set of indices
    hide_on_table_def = set()

    # snapshots для детекту дій бота/добору/скидання
    prev_table_attacks = []
    prev_table_def = []
    prev_player_n = len(game.player_hand)
    prev_bot_n = len(game.bot_hand)
    prev_deck_n = len(game.deck)

    # щоб не плутати координати руки гравця
    def get_player_hand_y():
        return H - bottom_bar_h - CARD_H - 10

    # -------------- ГОЛОВНИЙ ЦИКЛ --------------
    while True:
        clock.tick(FPS)

        # ====== Обробка подій ======
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit(); sys.exit()

            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_r:
                    try:
                        rules = load_rules("rules.json")
                        game.reload_rules(rules)
                        play_rule()
                    except Exception as e:
                        game.message = f"❌ rules.json error: {e}"

                # ✅ Перезапуск після кінця гри
                if event.key == pygame.K_n:
                    game = new_game()
                    selected_attack_index = None
                    anims.clear()
                    hide_on_table_attacks.clear()
                    hide_on_table_def.clear()
                    last_message = ""
                    last_rule_title = getattr(game, "rule_title", "")
                    prev_table_attacks = []
                    prev_table_def = []
                    prev_player_n = len(game.player_hand)
                    prev_bot_n = len(game.bot_hand)
                    prev_deck_n = len(game.deck)

            if event.type == pygame.MOUSEBUTTONDOWN and event.button == 1:
                mx, my = event.pos

                # кнопки
                if take_btn.collidepoint(mx, my):
                    # анімація "взяття": карти зі столу летять в руку гравця (якщо він захисник)
                    # (реальний перенос робить game.player_take)
                    game.player_take()
                    play_card()

                if end_btn.collidepoint(mx, my):
                    game.player_end_attack()

                # клік по атаках на столі -> вибір індексу для відбиття
                for i, a in enumerate(game.table_attacks):
                    r = table_attack_rect(i)
                    if r.collidepoint(mx, my):
                        selected_attack_index = i

                # клік по руці гравця
                hand_y = get_player_hand_y()
                hand_rects = hand_layout(len(game.player_hand), hand_y, W // 2, W - 2 * MARGIN_X)

                for idx, r in enumerate(hand_rects):
                    if r.collidepoint(mx, my):
                        card = game.player_hand[idx]

                        # --- АТАКА гравця ---
                        if game.attacker == "player" and game.phase == "attack":
                            # зробимо анімацію: карта з руки -> на стіл (в слот, який стане останнім)
                            # спочатку прогнозуємо dest index
                            dest_index = len(game.table_attacks)
                            dest_rect = table_attack_rect(dest_index)
                            # старт — з прямокутника у руці
                            surf = make_card_surface(imgs, card, fallback_text=True, font=font)
                            anims.append(Anim(surf, rect_center_topleft(r), rect_center_topleft(dest_rect), duration=0.22))
                            hide_on_table_attacks.add(dest_index)

                            ok = game.player_attack_with(card)
                            if ok:
                                play_card()
                            break

                        # --- ЗАХИСТ гравця ---
                        elif game.current_defender() == "player" and game.phase == "defend":
                            # якщо не вибрано — б’ємо першу непобиту
                            if selected_attack_index is None:
                                for i2, d2 in enumerate(game.table_defenses):
                                    if d2 is None:
                                        selected_attack_index = i2
                                        break

                            if selected_attack_index is not None:
                                dest_rect = table_def_rect(selected_attack_index)
                                surf = make_card_surface(imgs, card, fallback_text=True, font=font)
                                anims.append(Anim(surf, rect_center_topleft(r), rect_center_topleft(dest_rect), duration=0.22))
                                hide_on_table_def.add(selected_attack_index)

                                ok = game.player_defend_with(card, selected_attack_index)
                                if ok:
                                    play_card()

                                # якщо побили — знімаємо вибір
                                if (selected_attack_index < len(game.table_defenses)
                                        and game.table_defenses[selected_attack_index] is not None):
                                    selected_attack_index = None
                            break

        # ====== Детект змін (для анімацій і звуків) ======

        # 1) зміна правила -> звук
        cur_rule_title = getattr(game, "rule_title", "")
        if cur_rule_title != last_rule_title and cur_rule_title != "":
            play_rule()
            last_rule_title = cur_rule_title

        # 2) якщо змінилось повідомлення і воно від бота -> зазвичай він кладе карту
        if game.message != last_message:
            if isinstance(game.message, str) and game.message.startswith("💻"):
                play_card()
            last_message = game.message

        # 3) Анімації для бота/скидання/взяття/добору через порівняння snapshot’ів

        # --- ДОДАЛАСЬ атака на стіл ---
        if len(game.table_attacks) > len(prev_table_attacks):
            # нова атака = остання
            i = len(game.table_attacks) - 1
            new_card = game.table_attacks[i]
            # якщо атакує бот — летить з верхньої "руки бота"
            if game.attacker == "bot":
                start = bot_hand_area()
            else:
                # інколи підкидання міг зробити бот після твого відбиття
                start = bot_hand_area()
            dest = rect_center_topleft(table_attack_rect(i))
            surf = make_card_surface(imgs, new_card, fallback_text=True, font=font)
            anims.append(Anim(surf, start, dest, duration=0.22))
            hide_on_table_attacks.add(i)

        # --- ДОДАЛАСЬ карта захисту на стіл (бот відбився) ---
        if len(game.table_defenses) == len(prev_table_def) and len(game.table_defenses) > 0:
            for i in range(len(game.table_defenses)):
                prevd = prev_table_def[i] if i < len(prev_table_def) else None
                curd = game.table_defenses[i]
                if prevd is None and curd is not None:
                    # бот поклав захист
                    start = bot_hand_area()
                    dest = rect_center_topleft(table_def_rect(i))
                    surf = make_card_surface(imgs, curd, fallback_text=True, font=font)
                    anims.append(Anim(surf, start, dest, duration=0.22))
                    hide_on_table_def.add(i)

        # --- СТІЛ ОЧИСТИВСЯ: або "скинули", або "взяли" ---
        prev_any = len(prev_table_attacks) > 0
        now_empty = len(game.table_attacks) == 0 and len(game.table_defenses) == 0
        if prev_any and now_empty:
            # що сталося? дивимось на message
            msg = (game.message or "").lower()
            took = ("взяв" in msg) or ("бере" in msg) or ("бер" in msg)
            # куди летять карти:
            if took:
                # оборонець взяв
                defender = game.current_defender()  # після end_round_defender_took() attacker лишається тим самим, defender = інший
                # Але повідомлення означає "оборонец взяв", тож зараз оборонець = той, хто НЕ attacker.
                # Спрощено: якщо attacker == player -> взяв bot, і навпаки
                to_bot = (game.attacker == "player")
                dest = bot_hand_area() if to_bot else player_hand_area(get_player_hand_y())
            else:
                # відбито -> в "скидання"
                dest = get_discard_pos()

            # анімувати всі карти, що були на столі
            for i, a in enumerate(prev_table_attacks):
                surf = make_card_surface(imgs, a, fallback_text=True, font=font)
                anims.append(Anim(surf, rect_center_topleft(table_attack_rect(i)), dest, duration=0.20))
            for i, d in enumerate(prev_table_def):
                if d is not None:
                    surf = make_card_surface(imgs, d, fallback_text=True, font=font)
                    anims.append(Anim(surf, rect_center_topleft(table_def_rect(i)), dest, duration=0.20))

            hide_on_table_attacks.clear()
            hide_on_table_def.clear()

        # --- ДОБІР (колода зменшилась, руки виросли) ---
        # ми не знаємо які карти, тому летить "сорочка"
        if len(game.deck) < prev_deck_n:
            gained_player = max(0, len(game.player_hand) - prev_player_n)
            gained_bot = max(0, len(game.bot_hand) - prev_bot_n)

            back = imgs.back
            if back is None:
                # fallback сорочка
                back = pygame.Surface((CARD_W, CARD_H))
                back.fill((180, 180, 180))

            deck_pos = get_deck_pos()

            # гравцю
            if gained_player > 0:
                hand_y = get_player_hand_y()
                dest = player_hand_area(hand_y)
                for _ in range(gained_player):
                    anims.append(Anim(back, deck_pos, dest, duration=0.18))

            # боту
            if gained_bot > 0:
                dest = bot_hand_area()
                for _ in range(gained_bot):
                    anims.append(Anim(back, deck_pos, dest, duration=0.18))

        # оновлюємо snapshot
        prev_table_attacks = list(game.table_attacks)
        prev_table_def = list(game.table_defenses)
        prev_player_n = len(game.player_hand)
        prev_bot_n = len(game.bot_hand)
        prev_deck_n = len(game.deck)

        # ====== МАЛЮВАННЯ ======
        screen.fill(BG)

        # Верхня панель (зроби довшою -> зміни тут висоту, напр. 110)
        TOP_PANEL_H = 90
        pygame.draw.rect(screen, PANEL, pygame.Rect(0, 0, W, TOP_PANEL_H))

        trump_sym = SUIT_SYMBOLS.get(game.trump_suit, game.trump_suit)
        draw_text(screen, f"Козир: {game.trump_card.rank}{trump_sym}", 20, 12, font_big, WHITE)
        draw_text(screen, f"Колода: {len(game.deck)}", 20, 44, font, WHITE)

        who = "Ти" if game.attacker == "player" else "Бот"
        draw_text(screen, f"Атакує: {who}", 420, 14, font_big, YELLOW)

        if hasattr(game, "rule_title"):
            draw_text(screen, f"Правило: {game.rule_title}", 420, 64, font, WHITE)

        if game.attacker == "player" and game.phase == "attack":
            adds_left = max(0, game.rules["max_additions"] - game.additions_used) if len(game.table_attacks) >= 1 else game.rules["max_additions"]
            draw_text(screen, f"Фаза: Атака (підкидань лишилось: {adds_left})", 420, 44, font, WHITE)
        elif game.current_defender() == "player" and game.phase == "defend":
            draw_text(screen, "Фаза: Твій захист (клікни на атаку, потім карту)", 420, 44, font, WHITE)
        else:
            draw_text(screen, f"Фаза: {game.phase}", 420, 44, font, WHITE)

        # Показати позицію колоди (візуально)
        deck_x, deck_y = get_deck_pos()
        if imgs.back:
            screen.blit(imgs.back, (deck_x, deck_y))
        else:
            pygame.draw.rect(screen, (180, 180, 180), pygame.Rect(deck_x, deck_y, CARD_W, CARD_H), border_radius=8)

        # Стіл (атаки/захисти)
        for i, attack in enumerate(game.table_attacks):
            a_rect = table_attack_rect(i)

            if selected_attack_index == i:
                pygame.draw.rect(screen, YELLOW, a_rect.inflate(10, 10), width=3, border_radius=8)

            # якщо йде анімація для цього слоту — тимчасово не малюємо карту на місці
            if i not in hide_on_table_attacks:
                a_img = imgs.get(attack.code())
                if a_img:
                    screen.blit(a_img, a_rect)
                else:
                    pygame.draw.rect(screen, WHITE, a_rect, border_radius=8)
                    draw_text(screen, attack.code(), a_rect.x + 10, a_rect.y + 10, font, BLACK)

            # оборона
            d = game.table_defenses[i] if i < len(game.table_defenses) else None
            d_rect = table_def_rect(i)
            if d is not None:
                if i not in hide_on_table_def:
                    d_img = imgs.get(d.code())
                    if d_img:
                        screen.blit(d_img, d_rect)
                    else:
                        pygame.draw.rect(screen, WHITE, d_rect, border_radius=8)
                        draw_text(screen, d.code(), d_rect.x + 10, d_rect.y + 10, font, BLACK)
            else:
                pygame.draw.rect(screen, (200, 200, 200), d_rect, width=2, border_radius=8)

        # Рука бота
        bot_y = 100
        bot_rects = hand_layout(len(game.bot_hand), bot_y, W // 2, W - 2 * MARGIN_X)
        for r in bot_rects:
            if imgs.back:
                screen.blit(imgs.back, r)
            else:
                pygame.draw.rect(screen, (180, 180, 180), r, border_radius=8)

        # Рука гравця
        hand_y = get_player_hand_y()
        hand_rects = hand_layout(len(game.player_hand), hand_y, W // 2, W - 2 * MARGIN_X)
        for idx, r in enumerate(hand_rects):
            c = game.player_hand[idx]
            img = imgs.get(c.code())
            if img:
                screen.blit(img, r)
            else:
                pygame.draw.rect(screen, WHITE, r, border_radius=8)
                draw_text(screen, c.code(), r.x + 10, r.y + 10, font, BLACK)

        # Нижня панель
        pygame.draw.rect(screen, PANEL, pygame.Rect(0, H - bottom_bar_h, W, bottom_bar_h))
        rect_button(screen, take_btn, "Взяти", font_big, bg=RED)
        rect_button(screen, end_btn, "Закінчити атаку", font_big, bg=(80, 120, 220))

        draw_text(screen, "R — перезагрузити rules.json    N — Нова гра", 30, H - 105, font, WHITE)
        if game.message:
            draw_text(screen, game.message, 470, H - 98, font, WHITE)

        # ====== Малюємо анімації поверх ======
        # чистимо завершені
        new_anims = []
        for a in anims:
            a.draw(screen)
            if a.alive():
                new_anims.append(a)
        anims = new_anims

        # коли анімації закінчились — дозволяємо показ карт на столі
        if not anims:
            hide_on_table_attacks.clear()
            hide_on_table_def.clear()

        # ====== Перевірка переможця + екран кінця (БЕЗ виходу) ======
        wnr = game.winner()
        if wnr is not None:
            overlay = pygame.Surface((W, H), pygame.SRCALPHA)
            overlay.fill((0, 0, 0, 160))
            screen.blit(overlay, (0, 0))
            msg = "ТИ ВИГРАВ!" if wnr == "player" else "ВИГРАВ БОТ!"
            draw_text(screen, msg, W // 2 - 120, H // 2 - 40, font_big, YELLOW)
            draw_text(screen, "Натисни N — нова гра", W // 2 - 140, H // 2 + 10, font, WHITE)
            draw_text(screen, "ESC — вихід", W // 2 - 70, H // 2 + 40, font, WHITE)

            pygame.display.flip()

            # чекаємо натискання N/ESC, але вікно не закриваємо
            waiting = True
            while waiting:
                clock.tick(30)
                for e in pygame.event.get():
                    if e.type == pygame.QUIT:
                        pygame.quit(); sys.exit()
                    if e.type == pygame.KEYDOWN:
                        if e.key == pygame.K_ESCAPE:
                            pygame.quit(); sys.exit()
                        if e.key == pygame.K_n:
                            game = new_game()
                            selected_attack_index = None
                            anims.clear()
                            hide_on_table_attacks.clear()
                            hide_on_table_def.clear()
                            last_message = ""
                            last_rule_title = getattr(game, "rule_title", "")
                            prev_table_attacks = []
                            prev_table_def = []
                            prev_player_n = len(game.player_hand)
                            prev_bot_n = len(game.bot_hand)
                            prev_deck_n = len(game.deck)
                            waiting = False

        pygame.display.flip()


if __name__ == "__main__":
    main()
