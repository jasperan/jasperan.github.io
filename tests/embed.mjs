// Embeds the suggested questions with the page's own code and the shipped word table, and prints how
// close each one lands to the vector the full model gave it (1 is identical).
import { readFileSync } from "node:fs";

const read = (path, encoding) => readFileSync(new URL("../" + path, import.meta.url), encoding);
const page = read("index.html", "utf8");
const memory = JSON.parse(page.match(/id="memory">(.*?)<\/script>/s)[1]);
const code = page.slice(page.indexOf("/** BERT's"), page.indexOf("/* ---------- the weave"));
const embed = new Function(`const DIM = 256; ${code}; return embed;`)();

const table = new Uint8Array(read("assets/memory/table.bin")).buffer;
const vocab = read("assets/memory/vocab.txt", "utf8").split("\n");
const model = { ids: new Map(vocab.map((t, i) => [t, i])), scale: new Float32Array(table, 0, 256), cells: new Uint8Array(table, 1024) };

const dot = (a, b) => a.reduce((sum, x, i) => sum + x * b[i], 0);
const close = {};
for (const [question, stored] of Object.entries(memory.asked)) {
  const want = [...new Int8Array(Buffer.from(stored, "base64"))], got = [...embed(question, model)];
  close[question] = dot(want, got) / Math.sqrt(dot(want, want) * dot(got, got));
}
console.log(JSON.stringify(close));
