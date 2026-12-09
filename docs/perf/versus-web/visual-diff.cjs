/* Porównuje JPEG przed/po: średnia różnica i odsetek zmienionych pikseli. */
const fs = require('fs');
const path = require('path');
const jpeg = require('jpeg-js');

const root = path.resolve(__dirname, 'screens');
const before = path.join(root, 'before');
const after = path.join(root, 'after');
const names = fs.readdirSync(before).filter((name) => name.endsWith('.jpg')).sort();
let worst = 0;
for (const name of names) {
  const a = jpeg.decode(fs.readFileSync(path.join(before, name)), { useTArray: true });
  const b = jpeg.decode(fs.readFileSync(path.join(after, name)), { useTArray: true });
  if (a.width !== b.width || a.height !== b.height) {
    console.log(name, 'ROZMIAR', a.width, a.height, b.width, b.height);
    worst = 100;
    continue;
  }
  let changed = 0;
  let total = 0;
  let sum = 0;
  for (let index = 0; index < a.data.length; index += 4) {
    const diff = Math.max(
      Math.abs(a.data[index] - b.data[index]),
      Math.abs(a.data[index + 1] - b.data[index + 1]),
      Math.abs(a.data[index + 2] - b.data[index + 2]),
    );
    total += 1;
    sum += diff;
    if (diff > 16) changed += 1;
  }
  const percent = (changed / total) * 100;
  worst = Math.max(worst, percent);
  console.log(
    `${name}: średnia=${(sum / total).toFixed(2)} zmienione=${percent.toFixed(2)}% (${changed}/${total})`,
  );
}
console.log(`najgorszy odsetek zmienionych pikseli: ${worst.toFixed(2)}%`);
