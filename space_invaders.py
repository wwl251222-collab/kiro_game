import pygame
import random
import sys
import math
import array

# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------
SCREEN_WIDTH = 800
SCREEN_HEIGHT = 600
FPS = 60

# Colors
BLACK = (0, 0, 0)
WHITE = (255, 255, 255)
GREEN = (0, 255, 0)
RED = (255, 0, 0)
CYAN = (0, 255, 255)
YELLOW = (255, 255, 0)
MAGENTA = (255, 0, 255)

PLAYER_SPEED = 5
BULLET_SPEED = 7
ENEMY_BULLET_SPEED = 4
ENEMY_DROP = 20
ENEMY_H_SPEED = 1
SAMPLE_RATE = 44100


# ---------------------------------------------------------------------------
# Sound synthesis – generate retro sound effects from code, no files needed
# ---------------------------------------------------------------------------
def _make_sound(duration, freq_func, volume=0.3, fade_out=True):
    """Build a pygame Sound from a frequency function f(t) -> freq."""
    n_samples = int(SAMPLE_RATE * duration)
    buf = array.array("h")  # signed 16-bit samples
    phase = 0.0
    for i in range(n_samples):
        t = i / SAMPLE_RATE
        freq = freq_func(t)
        phase += freq / SAMPLE_RATE
        # Square-ish wave (clipped sine for that retro bite)
        val = math.sin(2.0 * math.pi * phase)
        val = max(-0.6, min(0.6, val * 2.0))  # clip for square-ish tone
        env = 1.0
        if fade_out:
            env = max(0.0, 1.0 - t / duration)
        sample = int(val * volume * 32767 * env)
        buf.append(sample)
    return pygame.mixer.Sound(buffer=buf)


def make_shoot_sound():
    """Short high-pitched laser zap."""
    return _make_sound(0.15, lambda t: 1200 - t * 5000, volume=0.25)


def make_enemy_explode_sound():
    """Quick descending pop."""
    return _make_sound(0.2, lambda t: 400 - t * 1500, volume=0.3)


def make_player_hit_sound():
    """Low thud when the player takes damage."""
    return _make_sound(0.35, lambda t: 150 + math.sin(t * 40) * 80, volume=0.4)


def make_enemy_shoot_sound():
    """Subtle high blip for enemy fire."""
    return _make_sound(0.1, lambda t: 800 + t * 2000, volume=0.12)


def make_wave_clear_sound():
    """Rising triumphant jingle."""
    def freq(t):
        if t < 0.12:
            return 523  # C5
        elif t < 0.24:
            return 659  # E5
        elif t < 0.36:
            return 784  # G5
        else:
            return 1047  # C6
    return _make_sound(0.5, freq, volume=0.3, fade_out=False)


def make_game_over_sound():
    """Descending sad tone."""
    return _make_sound(0.6, lambda t: 500 - t * 600, volume=0.35)


# ---------------------------------------------------------------------------
# Helper – draw simple pixel-art style sprites with rectangles
# ---------------------------------------------------------------------------
def draw_player(surface, x, y):
    """Draw a small spaceship centred at (x, y)."""
    # Body
    pygame.draw.rect(surface, GREEN, (x - 15, y - 5, 30, 10))
    # Cockpit
    pygame.draw.rect(surface, CYAN, (x - 5, y - 15, 10, 10))
    # Wings
    pygame.draw.rect(surface, GREEN, (x - 25, y + 5, 10, 5))
    pygame.draw.rect(surface, GREEN, (x + 15, y + 5, 10, 5))


def draw_enemy(surface, x, y, color):
    """Draw an alien centred at (x, y)."""
    pygame.draw.rect(surface, color, (x - 12, y - 8, 24, 16))
    # Eyes
    pygame.draw.rect(surface, WHITE, (x - 8, y - 5, 5, 5))
    pygame.draw.rect(surface, WHITE, (x + 3, y - 5, 5, 5))
    # Antennae
    pygame.draw.rect(surface, color, (x - 10, y - 14, 3, 6))
    pygame.draw.rect(surface, color, (x + 7, y - 14, 3, 6))


def draw_barrier_block(surface, x, y):
    pygame.draw.rect(surface, GREEN, (x, y, 6, 6))


# ---------------------------------------------------------------------------
# Game classes
# ---------------------------------------------------------------------------
class Player:
    def __init__(self):
        self.x = SCREEN_WIDTH // 2
        self.y = SCREEN_HEIGHT - 50
        self.width = 50
        self.height = 30
        self.lives = 3
        self.cooldown = 0

    @property
    def rect(self):
        return pygame.Rect(self.x - 25, self.y - 15, self.width, self.height)

    def update(self, keys):
        if keys[pygame.K_LEFT]:
            self.x = max(self.x - PLAYER_SPEED, 30)
        if keys[pygame.K_RIGHT]:
            self.x = min(self.x + PLAYER_SPEED, SCREEN_WIDTH - 30)
        if self.cooldown > 0:
            self.cooldown -= 1

    def shoot(self):
        if self.cooldown == 0:
            self.cooldown = 20  # fire-rate limiter
            return Bullet(self.x, self.y - 15, -BULLET_SPEED, CYAN)
        return None

    def draw(self, surface):
        draw_player(surface, self.x, self.y)


class Bullet:
    def __init__(self, x, y, speed, color):
        self.x = x
        self.y = y
        self.speed = speed
        self.color = color
        self.width = 4
        self.height = 10

    @property
    def rect(self):
        return pygame.Rect(self.x - 2, self.y - 5, self.width, self.height)

    def update(self):
        self.y += self.speed

    def draw(self, surface):
        pygame.draw.rect(surface, self.color, self.rect)

    def off_screen(self):
        return self.y < -10 or self.y > SCREEN_HEIGHT + 10


class Enemy:
    def __init__(self, x, y, color, points):
        self.x = x
        self.y = y
        self.color = color
        self.points = points
        self.width = 30
        self.height = 20

    @property
    def rect(self):
        return pygame.Rect(self.x - 15, self.y - 10, self.width, self.height)

    def draw(self, surface):
        draw_enemy(surface, self.x, self.y, self.color)


class Barrier:
    """A destructible barrier made of small blocks."""

    def __init__(self, cx, cy):
        self.blocks = []
        pattern = [
            "  XXXXXX  ",
            " XXXXXXXX ",
            "XXXXXXXXXX",
            "XXXXXXXXXX",
            "XXX    XXX",
        ]
        bw = 6
        start_x = cx - len(pattern[0]) * bw // 2
        start_y = cy
        for row_i, row in enumerate(pattern):
            for col_i, ch in enumerate(row):
                if ch == "X":
                    self.blocks.append(
                        pygame.Rect(start_x + col_i * bw, start_y + row_i * bw, bw, bw)
                    )

    def draw(self, surface):
        for b in self.blocks:
            pygame.draw.rect(surface, GREEN, b)

    def check_collision(self, bullet_rect):
        for b in self.blocks[:]:
            if b.colliderect(bullet_rect):
                self.blocks.remove(b)
                return True
        return False


# ---------------------------------------------------------------------------
# Wave / enemy grid helpers
# ---------------------------------------------------------------------------
def create_enemies(wave):
    """Return a list of enemies arranged in a grid. More rows as waves go up."""
    rows = min(5 + wave // 2, 7)
    cols = 10
    enemies = []
    row_configs = [
        (MAGENTA, 40),
        (RED, 30),
        (RED, 30),
        (YELLOW, 20),
        (YELLOW, 20),
        (WHITE, 10),
        (WHITE, 10),
    ]
    for r in range(rows):
        color, pts = row_configs[r % len(row_configs)]
        for c in range(cols):
            ex = 100 + c * 60
            ey = 60 + r * 40
            enemies.append(Enemy(ex, ey, color, pts))
    return enemies


def create_barriers():
    positions = [150, 350, 550]
    return [Barrier(px, SCREEN_HEIGHT - 130) for px in positions]


# ---------------------------------------------------------------------------
# Main game
# ---------------------------------------------------------------------------
def main():
    pygame.mixer.pre_init(SAMPLE_RATE, -16, 1, 512)
    pygame.init()
    screen = pygame.display.set_mode((SCREEN_WIDTH, SCREEN_HEIGHT))
    pygame.display.set_caption("Space Invaders")
    clock = pygame.time.Clock()
    font = pygame.font.SysFont("consolas", 24)
    big_font = pygame.font.SysFont("consolas", 48)

    # Synthesised sound effects
    snd_shoot = make_shoot_sound()
    snd_enemy_explode = make_enemy_explode_sound()
    snd_player_hit = make_player_hit_sound()
    snd_enemy_shoot = make_enemy_shoot_sound()
    snd_wave_clear = make_wave_clear_sound()
    snd_game_over = make_game_over_sound()

    title_font = pygame.font.SysFont("consolas", 56)
    ctrl_font = pygame.font.SysFont("consolas", 16)

    # ------------------------------------------------------------------
    # Title / Start screen
    # ------------------------------------------------------------------
    waiting_for_start = True
    blink_timer = 0
    while waiting_for_start:
        clock.tick(FPS)
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                pygame.quit()
                sys.exit()
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    pygame.quit()
                    sys.exit()
                if event.key == pygame.K_RETURN or event.key == pygame.K_KP_ENTER:
                    waiting_for_start = False

        screen.fill(BLACK)

        # Stars
        random.seed(42)
        for _ in range(80):
            sx = random.randint(0, SCREEN_WIDTH)
            sy = random.randint(0, SCREEN_HEIGHT)
            screen.set_at((sx, sy), WHITE)
        random.seed()

        # Title
        title_lbl = title_font.render("SPACE INVADERS", True, GREEN)
        screen.blit(title_lbl, (SCREEN_WIDTH // 2 - title_lbl.get_width() // 2, 150))

        # Decorative aliens
        for i, color in enumerate([MAGENTA, RED, YELLOW, WHITE]):
            draw_enemy(screen, 300 + i * 60, 260, color)
            pts = [40, 30, 20, 10][i]
            pts_lbl = font.render(f"= {pts} pts", True, WHITE)
            screen.blit(pts_lbl, (330 + i * 60, 252))
            # Only show one row to keep it clean
            break
        # Point table
        point_entries = [
            (MAGENTA, "= 40 pts"),
            (RED, "= 30 pts"),
            (YELLOW, "= 20 pts"),
            (WHITE, "= 10 pts"),
        ]
        for i, (color, label) in enumerate(point_entries):
            draw_enemy(screen, 280, 250 + i * 40, color)
            pts_lbl = font.render(label, True, WHITE)
            screen.blit(pts_lbl, (310, 243 + i * 40))

        # Blinking "Press ENTER" prompt
        blink_timer += 1
        if (blink_timer // 30) % 2 == 0:
            start_lbl = font.render("Press ENTER to Start", True, CYAN)
            screen.blit(start_lbl, (SCREEN_WIDTH // 2 - start_lbl.get_width() // 2, 430))

        # Controls
        controls = ctrl_font.render(
            "\u2190 \u2192 : Move   |   SPACE : Shoot   |   R : Restart   |   ESC : Quit",
            True, (140, 140, 140),
        )
        screen.blit(controls, (SCREEN_WIDTH // 2 - controls.get_width() // 2, SCREEN_HEIGHT - 20))

        pygame.display.flip()

    # ------------------------------------------------------------------
    # Game state
    # ------------------------------------------------------------------
    player = Player()
    wave = 0
    enemies = create_enemies(wave)
    barriers = create_barriers()
    player_bullets = []
    enemy_bullets = []
    score = 0
    direction = 1  # 1 = right, -1 = left
    move_timer = 0
    move_delay = 30  # frames between enemy steps – decreases as enemies die
    enemy_shoot_chance = 0.002
    game_over = False
    victory = False

    running = True
    while running:
        clock.tick(FPS)

        # --- Events ---
        for event in pygame.event.get():
            if event.type == pygame.QUIT:
                running = False
            if event.type == pygame.KEYDOWN:
                if event.key == pygame.K_ESCAPE:
                    running = False
                if event.key == pygame.K_r and game_over:
                    # Restart
                    player = Player()
                    wave = 0
                    enemies = create_enemies(wave)
                    barriers = create_barriers()
                    player_bullets.clear()
                    enemy_bullets.clear()
                    score = 0
                    direction = 1
                    move_timer = 0
                    move_delay = 30
                    game_over = False
                    victory = False

        if game_over:
            # Draw game-over / victory overlay
            screen.fill(BLACK)
            if victory:
                label = big_font.render("YOU WIN!", True, GREEN)
            else:
                label = big_font.render("GAME OVER", True, RED)
            screen.blit(label, (SCREEN_WIDTH // 2 - label.get_width() // 2, 220))
            score_lbl = font.render(f"Score: {score}", True, WHITE)
            screen.blit(score_lbl, (SCREEN_WIDTH // 2 - score_lbl.get_width() // 2, 290))
            restart_lbl = font.render("Press R to restart  |  ESC to quit", True, WHITE)
            screen.blit(restart_lbl, (SCREEN_WIDTH // 2 - restart_lbl.get_width() // 2, 340))
            pygame.display.flip()
            continue

        keys = pygame.key.get_pressed()

        # --- Player update ---
        player.update(keys)
        if keys[pygame.K_SPACE]:
            b = player.shoot()
            if b:
                player_bullets.append(b)
                snd_shoot.play()

        # --- Bullet updates ---
        for b in player_bullets:
            b.update()
        for b in enemy_bullets:
            b.update()
        player_bullets = [b for b in player_bullets if not b.off_screen()]
        enemy_bullets = [b for b in enemy_bullets if not b.off_screen()]

        # --- Enemy movement ---
        move_timer += 1
        if move_timer >= move_delay:
            move_timer = 0
            drop = False
            for e in enemies:
                e.x += ENEMY_H_SPEED * direction * (1 + wave * 0.3)
            # Check bounds
            for e in enemies:
                if e.x >= SCREEN_WIDTH - 30 or e.x <= 30:
                    drop = True
                    break
            if drop:
                direction *= -1
                for e in enemies:
                    e.y += ENEMY_DROP

        # Dynamic speed: fewer enemies → faster movement
        if enemies:
            move_delay = max(5, 30 - (50 - len(enemies)) // 2)

        # --- Enemy shooting ---
        for e in enemies:
            if random.random() < enemy_shoot_chance * (1 + wave * 0.2):
                enemy_bullets.append(Bullet(e.x, e.y + 10, ENEMY_BULLET_SPEED, RED))
                snd_enemy_shoot.play()

        # --- Collision: player bullets vs enemies ---
        for b in player_bullets[:]:
            for e in enemies[:]:
                if b.rect.colliderect(e.rect):
                    if b in player_bullets:
                        player_bullets.remove(b)
                    enemies.remove(e)
                    score += e.points
                    snd_enemy_explode.play()
                    break

        # --- Collision: bullets vs barriers ---
        for b in player_bullets[:]:
            for barrier in barriers:
                if barrier.check_collision(b.rect):
                    if b in player_bullets:
                        player_bullets.remove(b)
                    break
        for b in enemy_bullets[:]:
            for barrier in barriers:
                if barrier.check_collision(b.rect):
                    if b in enemy_bullets:
                        enemy_bullets.remove(b)
                    break

        # --- Collision: enemy bullets vs player ---
        for b in enemy_bullets[:]:
            if b.rect.colliderect(player.rect):
                enemy_bullets.remove(b)
                player.lives -= 1
                snd_player_hit.play()
                if player.lives <= 0:
                    game_over = True
                    snd_game_over.play()

        # --- Enemies reaching the bottom ---
        for e in enemies:
            if e.y >= SCREEN_HEIGHT - 60:
                game_over = True
                snd_game_over.play()
                break

        # --- Wave cleared ---
        if not enemies and not game_over:
            wave += 1
            if wave >= 5:
                game_over = True
                victory = True
                snd_wave_clear.play()
            else:
                snd_wave_clear.play()
                enemies = create_enemies(wave)
                enemy_bullets.clear()
                direction = 1
                move_timer = 0

        # --- Drawing ---
        screen.fill(BLACK)

        # Stars background
        random.seed(42)
        for _ in range(80):
            sx = random.randint(0, SCREEN_WIDTH)
            sy = random.randint(0, SCREEN_HEIGHT)
            screen.set_at((sx, sy), WHITE)
        random.seed()  # re-seed so gameplay randomness isn't affected

        player.draw(screen)
        for e in enemies:
            e.draw(screen)
        for b in player_bullets:
            b.draw(screen)
        for b in enemy_bullets:
            b.draw(screen)
        for barrier in barriers:
            barrier.draw(screen)

        # HUD
        score_text = font.render(f"Score: {score}", True, WHITE)
        lives_text = font.render(f"Lives: {player.lives}", True, GREEN)
        wave_text = font.render(f"Wave: {wave + 1}", True, YELLOW)
        screen.blit(score_text, (10, 10))
        screen.blit(lives_text, (SCREEN_WIDTH - 130, 10))
        screen.blit(wave_text, (SCREEN_WIDTH // 2 - 40, 10))

        # Controls guide at the bottom
        controls = ctrl_font.render(
            "\u2190 \u2192 : Move   |   SPACE : Shoot   |   R : Restart   |   ESC : Quit",
            True, (140, 140, 140),
        )
        screen.blit(controls, (SCREEN_WIDTH // 2 - controls.get_width() // 2, SCREEN_HEIGHT - 20))

        pygame.display.flip()

    pygame.quit()
    sys.exit()


if __name__ == "__main__":
    main()
