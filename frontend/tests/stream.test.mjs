import test from "node:test";
import assert from "node:assert/strict";
import {parseFrames} from "../app/stream.ts";
test("buffers partial events",()=>{
 const a=parseFrames('data: {"text":"hel');
 assert.equal(a.events.length,0);
 const b=parseFrames(a.remainder+'lo"}\n\ndata: {"done":true}\n\n');
 assert.deepEqual(b.events,[{text:"hello"},{done:true}]);
 assert.equal(b.remainder,"");
});
test("ignores non-data frames",()=>{
 assert.deepEqual(parseFrames(": keepalive\n\n").events,[]);
});
