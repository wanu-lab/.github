// build 를 흉내 낸다. MONGODB_URI 가 있으면 그 주소에 정말 연결되는지 본다.
import { mkdirSync, copyFileSync } from "node:fs";
import { connect } from "node:net";
import { setTimeout as sleep } from "node:timers/promises";

const reach = (port, host) =>
  new Promise((ok) => {
    const s = connect(port, host, () => (s.destroy(), ok(true)));
    s.on("error", () => ok(false));
  });

if (process.env.MONGODB_URI) {
  const { hostname, port } = new URL(process.env.MONGODB_URI);
  let up = false;
  for (let i = 0; i < 30 && !up; i++) up = (await reach(Number(port), hostname)) || (await sleep(1000), false);
  if (!up) throw new Error("MongoDB 에 연결되지 않습니다");
  console.log("MongoDB 에 연결됨");
}
mkdirSync("dist", { recursive: true });
copyFileSync("src/add.js", "dist/add.js");
