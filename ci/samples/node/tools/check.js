// eslint 와 prettier 를 대신하는 아주 작은 검사. 견본에 큰 패키지를 넣지 않으려고 쓴다.
import { readFileSync } from "node:fs";

const text = readFileSync("src/add.js", "utf8");
const bad = { lint: /\bvar\b/, format: /[ \t]+$/m }[process.argv[2]];
if (!bad || bad.test(text)) {
  console.error(`src/add.js: ${process.argv[2]} 오류`);
  process.exit(1);
}
