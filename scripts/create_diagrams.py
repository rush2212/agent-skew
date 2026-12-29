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


if __name__ == "__main__":
    OUT.mkdir(exist_ok=True)
    write_race()
    write_boundary()
    write_safe_tool()
    print("created diagrams in", OUT)
