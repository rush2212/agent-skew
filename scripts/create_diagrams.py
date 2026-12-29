from pathlib import Path

from PIL import Image, ImageDraw, ImageFont


ROOT = Path(__file__).resolve().parents[1]
OUT = ROOT / "assets"
FONT_DIR = Path("/usr/share/fonts/truetype/dejavu")


def font(size, bold=False):
    name = "DejaVuSans-Bold.ttf" if bold else "DejaVuSans.ttf"
    return ImageFont.truetype(FONT_DIR / name, size)


NAVY = "#10233F"
BLUE = "#2563EB"
LIGHT_BLUE = "#DBEAFE"
RED = "#DC2626"
LIGHT_RED = "#FEE2E2"
GREEN = "#15803D"
LIGHT_GREEN = "#DCFCE7"
AMBER = "#B45309"
LIGHT_AMBER = "#FEF3C7"
INK = "#1F2937"
MUTED = "#64748B"
LINE = "#CBD5E1"
WHITE = "#FFFFFF"
BG = "#F8FAFC"


def setup(title, width=1600, height=900):
    image = Image.new("RGB", (width, height), BG)
    draw = ImageDraw.Draw(image)
    draw.text((70, 48), title, fill=NAVY, font=font(42, True))
    return image, draw


def rounded(draw, box, fill, outline=LINE, radius=22, width=3):
    draw.rounded_rectangle(box, radius=radius, fill=fill, outline=outline, width=width)


def center(draw, box, text, fill=INK, f=None):
    f = f or font(25)
    left, top, right, bottom = draw.textbbox((0, 0), text, font=f)
    draw.text(((box[0] + box[2] - right + left) / 2,
               (box[1] + box[3] - bottom + top) / 2), text, fill=fill, font=f)


def label(draw, xy, text, fill=MUTED, f=None):
    draw.text(xy, text, fill=fill, font=f or font(22))


def arrow(draw, start, end, fill=BLUE, width=6):
    draw.line([start, end], fill=fill, width=width)
    x1, y1 = start
    x2, y2 = end
    if abs(x2 - x1) >= abs(y2 - y1):
        points = [(x2, y2), (x2 - 18, y2 - 11), (x2 - 18, y2 + 11)] if x2 > x1 else [(x2, y2), (x2 + 18, y2 - 11), (x2 + 18, y2 + 11)]
    else:
        points = [(x2, y2), (x2 - 11, y2 - 18), (x2 + 11, y2 - 18)] if y2 > y1 else [(x2, y2), (x2 - 11, y2 + 18), (x2 + 11, y2 + 18)]
    draw.polygon(points, fill=fill)


def write_race():
    image, draw = setup("Write skew: two safe decisions, one broken rule")
    draw.text((70, 118), "Both agents read the same state, then update different rows.", fill=MUTED, font=font(24))
    x1, x2 = 160, 820
    draw.text((x1 + 100, 190), "Agent A", fill=BLUE, font=font(28, True))
    draw.text((x2 + 100, 190), "Agent B", fill=BLUE, font=font(28, True))
    steps = [
        ("1", "Read: 2 servers up", "Read: 2 servers up"),
        ("2", "Think: safe to stop web-1", "Think: safe to stop web-2"),
        ("3", "Write: web-1 offline", "Write: web-2 offline"),
    ]
    y = 255
    for num, left, right in steps:
        draw.ellipse((70, y + 6, 112, y + 48), fill=NAVY)
        center(draw, (70, y + 6, 112, y + 48), num, WHITE, font(22, True))
        rounded(draw, (x1, y, x1 + 420, y + 60), LIGHT_BLUE, BLUE)
        rounded(draw, (x2, y, x2 + 420, y + 60), LIGHT_BLUE, BLUE)
        center(draw, (x1, y, x1 + 420, y + 60), left, INK, font(23))
        center(draw, (x2, y, x2 + 420, y + 60), right, INK, font(23))
        y += 105
    draw.line((695, 225, 695, 595), fill=LINE, width=3)
    rounded(draw, (250, 670, 1350, 805), LIGHT_RED, RED, radius=28, width=4)
    center(draw, (250, 685, 1350, 745), "Final state: 0 servers in service", RED, font(33, True))
    center(draw, (250, 745, 1350, 795), "Each write was valid alone. Together, they violated the invariant.", INK, font(23))
    image.save(OUT / "write-skew-race.png", optimize=True)


def write_boundary():
    image, draw = setup("Why SERIALIZABLE on each tool call is not enough")
    draw.text((70, 118), "The model thinks between two independent database transactions.", fill=MUTED, font=font(24))
    y = 260
    draw.text((205, 195), "Agent A", fill=BLUE, font=font(28, True))
    draw.text((1085, 195), "Agent B", fill=BLUE, font=font(28, True))
    rounded(draw, (160, y, 610, y + 100), LIGHT_BLUE, BLUE)
    rounded(draw, (990, y, 1440, y + 100), LIGHT_BLUE, BLUE)
    center(draw, (160, y, 610, y + 100), "T1: read servers", INK, font(27, True))
    center(draw, (990, y, 1440, y + 100), "T1: read servers", INK, font(27, True))
    arrow(draw, (610, y + 50), (770, y + 50), BLUE)
    arrow(draw, (990, y + 50), (830, y + 50), BLUE)
    rounded(draw, (600, 425, 1000, 570), LIGHT_AMBER, AMBER, radius=25, width=4)
    center(draw, (600, 435, 1000, 485), "MODEL THINKS", AMBER, font(28, True))
    center(draw, (600, 485, 1000, 550), "the read is no longer protected", INK, font(20))
    arrow(draw, (385, 360), (385, 640), MUTED, 5)
    arrow(draw, (1215, 360), (1215, 640), MUTED, 5)
    rounded(draw, (160, 665, 610, 765), LIGHT_BLUE, BLUE)
    rounded(draw, (990, 665, 1440, 765), LIGHT_BLUE, BLUE)
    center(draw, (160, 665, 610, 765), "T2: update web-1", INK, font(27, True))
    center(draw, (990, 665, 1440, 765), "T2: update web-2", INK, font(27, True))
    rounded(draw, (500, 815, 1100, 865), LIGHT_RED, RED, radius=18, width=3)
    center(draw, (500, 815, 1100, 865), "PostgreSQL cannot see the decision gap", RED, font(24, True))
    image.save(OUT / "transaction-boundary.png", optimize=True)


def write_safe_tool():
    image, draw = setup("The safe pattern: check and write together")
    draw.text((70, 118), "Let the model think outside the transaction; let the tool enforce the rule.", fill=MUTED, font=font(24))
    boxes = [
        ((100, 285, 440, 455), LIGHT_BLUE, BLUE, "1. Model decides", "take web-1 offline"),
        ((630, 285, 970, 455), LIGHT_GREEN, GREEN, "2. Tool checks", "another server is up?"),
        ((1160, 285, 1500, 455), LIGHT_GREEN, GREEN, "3. Tool writes", "update + commit"),
    ]
    for box, fill, outline, heading, body in boxes:
        rounded(draw, box, fill, outline, radius=25, width=4)
        center(draw, (box[0], box[1] + 20, box[2], box[1] + 75), heading, outline, font(24, True))
        center(draw, (box[0], box[1] + 85, box[2], box[3] - 15), body, INK, font(22))
    arrow(draw, (440, 370), (630, 370), BLUE)
    arrow(draw, (970, 370), (1160, 370), GREEN)
    rounded(draw, (285, 590, 1315, 765), LIGHT_GREEN, GREEN, radius=28, width=4)
    center(draw, (285, 610, 1315, 670), "If the check fails", GREEN, font(30, True))
    center(draw, (285, 675, 1315, 730), "the tool refuses the action and returns a clear result", INK, font(24))
    label(draw, (100, 830), "Short transaction", GREEN, font(23, True))
    label(draw, (1195, 830), "Safe invariant", GREEN, font(23, True))
    image.save(OUT / "safe-check-and-write.png", optimize=True)


def write_production():
    image, draw = setup("Production design: scale the reads, protect the invariant", 1600, 1050)
    draw.text((70, 118), "Millions of users can share the platform; each invariant is owned by one authoritative write path.", fill=MUTED, font=font(24))

    rounded(draw, (90, 220, 360, 330), LIGHT_BLUE, BLUE, radius=22, width=3)
    center(draw, (90, 235, 360, 300), "Web / mobile clients", INK, font(25, True))
    rounded(draw, (90, 390, 360, 500), LIGHT_BLUE, BLUE, radius=22, width=3)
    center(draw, (90, 405, 360, 470), "AI agents", INK, font(25, True))
    arrow(draw, (360, 275), (500, 355), BLUE)
    arrow(draw, (360, 445), (500, 395), BLUE)

    rounded(draw, (500, 270, 820, 480), LIGHT_BLUE, BLUE, radius=24, width=4)
    center(draw, (500, 295, 820, 345), "API + command layer", BLUE, font(27, True))
    center(draw, (500, 355, 820, 410), "auth • rate limits", INK, font(22))
    center(draw, (500, 410, 820, 465), "idempotency keys", INK, font(22))
    arrow(draw, (820, 375), (970, 375), BLUE)

    rounded(draw, (970, 190, 1510, 560), LIGHT_GREEN, GREEN, radius=28, width=5)
    center(draw, (970, 215, 1510, 265), "Invariant command service", GREEN, font(28, True))
    center(draw, (970, 275, 1510, 330), "short SERIALIZABLE transaction", INK, font(23, True))
    rounded(draw, (1050, 355, 1430, 485), WHITE, GREEN, radius=20, width=3)
    center(draw, (1050, 370, 1430, 420), "check rule", GREEN, font(24, True))
    center(draw, (1050, 425, 1430, 475), "write state", GREEN, font(24, True))
    label(draw, (1010, 510), "The only place allowed to change protected state", GREEN, font(20))

    rounded(draw, (120, 670, 580, 900), LIGHT_BLUE, BLUE, radius=24, width=4)
    center(draw, (120, 695, 580, 745), "Primary database", BLUE, font(27, True))
    center(draw, (120, 770, 580, 825), "shard by tenant / resource group", INK, font(22))
    center(draw, (120, 840, 580, 890), "authoritative writes", INK, font(22))
    arrow(draw, (1120, 560), (350, 670), GREEN)

    rounded(draw, (680, 670, 1020, 900), LIGHT_AMBER, AMBER, radius=24, width=4)
    center(draw, (680, 695, 1020, 745), "Outbox", AMBER, font(27, True))
    center(draw, (680, 775, 1020, 825), "transactional event", INK, font(22))
    center(draw, (680, 840, 1020, 890), "reliable side effects", INK, font(22))
    arrow(draw, (580, 790), (680, 790), AMBER)

    rounded(draw, (1120, 670, 1510, 900), LIGHT_GREEN, GREEN, radius=24, width=4)
    center(draw, (1120, 695, 1510, 745), "Read replicas + cache", GREEN, font(27, True))
    center(draw, (1120, 775, 1510, 825), "dashboards / history", INK, font(22))
    center(draw, (1120, 840, 1510, 890), "never used for the final check", RED, font(20, True))
    arrow(draw, (820, 430), (1120, 730), GREEN)

    rounded(draw, (240, 955, 1360, 1010), LIGHT_RED, RED, radius=18, width=3)
    center(draw, (240, 955, 1360, 1010), "Scale horizontally outside the invariant; serialize only conflicting commands.", RED, font(23, True))
    image.save(OUT / "production-system-design.png", optimize=True)


def write_production_detailed():
    image, draw = setup("Detailed production architecture for invariant-safe agents", 2000, 1350)
    draw.text((70, 118), "Separate the slow reasoning path from the short, authoritative mutation path.", fill=MUTED, font=font(25))

    # User and edge layer.
    rounded(draw, (80, 220, 390, 350), LIGHT_BLUE, BLUE, radius=22, width=3)
    center(draw, (80, 238, 390, 290), "Users + AI agents", BLUE, font(25, True))
    center(draw, (80, 290, 390, 335), "web • mobile • API", INK, font(21))
    rounded(draw, (500, 220, 850, 350), LIGHT_BLUE, BLUE, radius=22, width=3)
    center(draw, (500, 238, 850, 290), "WAF / API gateway", BLUE, font(25, True))
    center(draw, (500, 290, 850, 335), "TLS • auth • quotas", INK, font(21))
    arrow(draw, (390, 285), (500, 285), BLUE)

    # Slow path.
    rounded(draw, (80, 430, 850, 650), LIGHT_AMBER, AMBER, radius=25, width=4)
    center(draw, (80, 450, 850, 500), "Slow agent path — no database transaction", AMBER, font(27, True))
    rounded(draw, (125, 535, 345, 615), WHITE, AMBER, radius=16, width=3)
    center(draw, (125, 545, 345, 605), "LLM gateway", INK, font(22, True))
    rounded(draw, (385, 535, 605, 615), WHITE, AMBER, radius=16, width=3)
    center(draw, (385, 545, 605, 605), "agent loop", INK, font(22, True))
    rounded(draw, (645, 535, 805, 615), WHITE, AMBER, radius=16, width=3)
    center(draw, (645, 545, 805, 605), "tools", INK, font(22, True))
    arrow(draw, (345, 575), (385, 575), AMBER, 4)
    arrow(draw, (605, 575), (645, 575), AMBER, 4)
    arrow(draw, (675, 350), (465, 430), AMBER)

    # Command path.
    rounded(draw, (950, 200, 1880, 650), LIGHT_GREEN, GREEN, radius=28, width=5)
    center(draw, (950, 225, 1880, 280), "Fast command path — authoritative write", GREEN, font(29, True))
    components = [
        (1000, "command API", "schema validation"),
        (1220, "idempotency", "request ID lookup"),
        (1440, "invariant", "check + write"),
        (1660, "audit", "result + trace"),
    ]
    for x, heading, body in components:
        rounded(draw, (x, 360, x + 180, 500), WHITE, GREEN, radius=16, width=3)
        center(draw, (x, 375, x + 180, 425), heading, GREEN, font(21, True))
        center(draw, (x + 8, 435, x + 172, 485), body, INK, font(18))
    for x in [1180, 1400, 1620]:
        arrow(draw, (x, 430), (x + 40, 430), GREEN, 4)
    arrow(draw, (850, 430), (950, 430), GREEN)

    # Data plane.
    rounded(draw, (80, 760, 1880, 1120), LIGHT_BLUE, BLUE, radius=28, width=5)
    center(draw, (80, 785, 1880, 840), "Data plane — partition independent invariant scopes", BLUE, font(29, True))
    shards = [
        (140, "Shard A", "tenant / pool group 1", "primary + replicas"),
        (650, "Shard B", "tenant / pool group 2", "primary + replicas"),
        (1160, "Shard C", "tenant / pool group 3", "primary + replicas"),
    ]
    for x, name, scope, detail in shards:
        rounded(draw, (x, 895, x + 400, 1055), WHITE, BLUE, radius=18, width=3)
        center(draw, (x, 910, x + 400, 955), name, BLUE, font(24, True))
        center(draw, (x, 960, x + 400, 1005), scope, INK, font(20))
        center(draw, (x, 1010, x + 400, 1045), detail, INK, font(18))
    rounded(draw, (1600, 895, 1815, 1055), WHITE, GREEN, radius=18, width=3)
    center(draw, (1600, 910, 1815, 955), "cache", GREEN, font(23, True))
    center(draw, (1600, 965, 1815, 1045), "reads only", INK, font(19))
    arrow(draw, (1440, 650), (340, 760), BLUE)
    arrow(draw, (1440, 650), (850, 760), BLUE)
    arrow(draw, (1440, 650), (1360, 760), BLUE)
    arrow(draw, (1440, 650), (1700, 760), GREEN)

    # Async and observability strip.
    rounded(draw, (80, 1170, 1880, 1280), LIGHT_AMBER, AMBER, radius=20, width=3)
    center(draw, (110, 1185, 500, 1265), "Outbox → event bus → workers", AMBER, font(23, True))
    center(draw, (650, 1185, 1050, 1265), "notifications • search • analytics", INK, font(21))
    center(draw, (1190, 1185, 1790, 1265), "metrics • traces • audit logs", INK, font(21))
    label(draw, (80, 1300), "Read replicas and caches may be eventually consistent. The invariant check always uses the selected primary shard.", RED, font(20, True))
    image.save(OUT / "production-system-design-detailed.png", optimize=True)


def write_request_lifecycle():
    image, draw = setup("Production request lifecycle: one safe mutation", 2000, 1200)
    draw.text((70, 118), "The LLM can be slow; the invariant transaction must be short, repeatable, and observable.", fill=MUTED, font=font(25))
    columns = [(100, "Client / agent"), (540, "Command service"), (980, "Primary shard"), (1420, "Outbox workers")]
    for x, title in columns:
        draw.text((x + 35, 205), title, fill=BLUE if x < 900 else GREEN, font=font(25, True))
        draw.line((x + 150, 260, x + 150, 1050), fill=LINE, width=4)
    events = [
        (300, 100, 540, "1. Send command + request_id", BLUE),
        (410, 540, 980, "2. Route by tenant / pool", BLUE),
        (520, 980, 1420, "3. Begin transaction", GREEN),
        (630, 1420, 980, "4. Lock invariant row", GREEN),
        (740, 980, 1420, "5. Validate + mutate", GREEN),
        (850, 1420, 980, "6. Commit outbox event", AMBER),
        (960, 980, 540, "7. Return result + trace ID", GREEN),
    ]
    for y, x1, x2, text, colour in events:
        arrow(draw, (x1 + 150, y), (x2 + 150, y), colour, 5)
        rounded(draw, (x1 + 165 if x2 > x1 else x2 + 165, y - 28, (x2 + 150 if x2 > x1 else x1 + 150) - 15, y + 28), WHITE, colour, radius=12, width=2)
        label(draw, (min(x1, x2) + 180, y - 13), text, INK, font(19))
    rounded(draw, (500, 1030, 1500, 1120), LIGHT_RED, RED, radius=18, width=3)
    center(draw, (500, 1040, 1500, 1100), "Duplicate request → return saved result | serialization conflict → retry with backoff", RED, font(22, True))
    image.save(OUT / "production-request-lifecycle.png", optimize=True)


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    write_race()
    write_boundary()
    write_safe_tool()
    write_production()
    write_production_detailed()
    write_request_lifecycle()
    print("created diagrams in", OUT)
