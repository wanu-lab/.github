import assert from "node:assert/strict";
import { test } from "node:test";
import { add } from "../src/add.js";

test("1 + 2 = 3", () => assert.equal(add(1, 2), 3));
