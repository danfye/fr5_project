"""Render one small positive rotation per joint for visual inspection."""

from pathlib import Path

from PIL import Image, ImageDraw

from render import Renderer


renderer = Renderer()
sheet = Image.new("RGB", (960, 360), "white")
draw = ImageDraw.Draw(sheet)
for joint in range(6):
    angles = [0.0] * 6
    angles[joint] = 15.0
    renderer.set_angles(angles)
    image = renderer.image().resize((320, 180))
    x, y = (joint % 3) * 320, (joint // 3) * 180
    sheet.paste(image, (x, y))
    draw.text((x + 10, y + 8), "J%d +15 deg" % (joint + 1), fill="black")
renderer.close()
output = Path(__file__).resolve().parents[2] / "work" / "joint_check.png"
output.parent.mkdir(parents=True, exist_ok=True)
sheet.save(output)
print(output)
