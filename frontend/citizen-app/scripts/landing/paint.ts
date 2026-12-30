/** The small stones of both apps, one for each colour of the cap, without letters. Drawn by bake.mjs. */
export function stones(w = 246, h = 330) {
  const draw = (cap: string) => {
    const el = document.createElement("canvas");
    el.width = w;
    el.height = h;
    const c = el.getContext("2d")!;
    const [side, foot, line] = [w * 0.07, h * 0.035, h * 0.335];
    const body = new Path2D();
    body.moveTo(side, h - foot);
    body.lineTo(side, h * 0.35);
    body.bezierCurveTo(side, -h * 0.105, w - side, -h * 0.105, w - side, h * 0.35);
    body.lineTo(w - side, h - foot);
    body.closePath();
    c.fillStyle = "#b7c2ba";
    c.beginPath();
    c.roundRect(0, h - foot, w, foot, 3);
    c.fill();
    c.save();
    c.clip(body);
    c.fillStyle = "#ffffff";
    c.fillRect(0, 0, w, h);
    c.fillStyle = cap;
    c.fillRect(0, 0, w, line);
    c.lineWidth = 7;
    c.strokeStyle = "#b7c2ba";
    c.stroke(body);
    c.beginPath();
    c.rect(0, 0, w, line);
    c.clip();
    c.strokeStyle = cap;
    c.stroke(body);
    c.restore();
    return el;
  };
  return { black: draw("#22302a"), yellow: draw("#f0b429"), red: draw("#b3201e"), green: draw("#2a8038") };
}
