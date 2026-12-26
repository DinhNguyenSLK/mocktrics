// Executed only in the disposable Node container.
const fs = require("node:fs");
const { isDeepStrictEqual } = require("node:util");

process.stdout.write("READY\n");
const data = JSON.parse(fs.readFileSync(0, "utf8"));
fs.writeFileSync("/tmp/submission.cjs", data.code, { flag: "wx" });
const solve = require("/tmp/submission.cjs")[data.entrypoint];
const args = structuredClone(data.input);

function invoke() {
  if (data.check === "repeat_append") {
    const [items, a, b] = args;
    const first = solve(items, a);
    const second = solve(items, b);
    return {
      actual: [first, second],
      valid: isDeepStrictEqual(args, data.input) && first !== items &&
        second !== items && first !== second,
    };
  }

  const actual = solve(...args);
  const valid = data.check !== "input_unchanged" ||
    (isDeepStrictEqual(args, data.input) && actual !== args[0]);
  return { actual, valid };
}

process.stdout.write(JSON.stringify(invoke()) + "\n");
