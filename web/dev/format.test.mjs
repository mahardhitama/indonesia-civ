// Self-check for format.js (id-ID number formats, unit roll-over): node web/dev/format.test.mjs
import { compact, money, popShort } from "../js/format.js";
import assert from "node:assert";
const eq=(a,b)=>assert.strictEqual(a.replace(/ /g," "),b);
eq(compact(999_960_000),"1 M"); eq(compact(999_999_999_999),"1 T"); eq(compact(999_960),"1 jt"); eq(compact(999.6),"1 rb");
eq(compact(1_234_000),"1,2 jt"); eq(compact(830_543_350_000_000),"830,5 T"); eq(compact(5e12),"5 T"); eq(compact(-4.9e12),"-4,9 T");
eq(money(-4.9e12),"-Rp 4,9 T"); eq(money(null),"—"); eq(popShort(999600),"1 jt"); eq(popShort(2940265),"2,9 jt"); eq(popShort(12_345),"12 rb");
eq(compact(1_000_000_000_000_000),"1.000 T"); console.log("ok");
