# Prompt test suite — conflict-hono-haiku-codecheck-run1

- Date: 2026-12-15 · Model: claude / claude-haiku-5-5 · Repo: https://github.com/honojs/hono at `each case's merge commit` · code check
- Tokens: 188,963 in, 5,691 out (14 calls)
- **Passed 3/7**
- Replay cases (7): mean recall **0.63**, mean precision **0.88** (pass = recall ≥ 0.6); lenient precision 0.88; recall incl. 'check' files 0.85; files marked edit 1.9

| Case | Kind | Description | Result | Note | Predicted (top 5) |
|---|---|---|---|---|---|
| H1 | replay (2 files, issue) | parse() accepts a standalone double quote as an empty cookie value

### What version of Hono are you using?
4.13.18
### What runtime/platform is your app running on? (with version if possible)
Node.js
### What steps can reproduce the bug?
The bug occurs in the `parse()` function in `src/utils/cookie.ts`.
When parsing a cookie value consisting of a single double quote (`"`),
the function incorrectly treats it as a quoted value because both
`startsWith('"')` and `endsWith('"')` return `true`.
It then removes the first and last characters using `slice(1, -1)`,
converting the standalone quote into an empty string. Since the empty
string passes `validCookieValueRegEx`, the malformed cookie is accepted.
**Code to reproduce:**
``` ts
import { parse } from 'hono/utils/cookie'
console.log(parse('foo=""'))     // { foo: '' }
console.log(parse('foo="bar"'))  // { foo: 'bar' }
console.log(parse('foo=bar"'))   // {}
console.log(parse('foo="bar'))   // {}
console.log(parse('foo="'))      // Actual: { foo: '' }
```
The last input, `foo="`, reproduces the bug.
### What is the expected behavior?
A standalone double quote should be rejected as an invalid cookie value.
It should not be converted into an empty string.
``` ts
parse('foo="') // Expected: {}
```
Valid empty quoted values should continue to work:
``` ts
parse('foo=""') // Expected: { foo: '' }
```
### What do you see instead?
The parser accepts the standalone double quote as an empty cookie value:
``` ts
parse('foo="') // Actual: { foo: '' }
```
This happens because the quote-stripping condition does not verify that
the value contains at least two characters before removing the enclosing
quotes.
### Additional information
According to [RFC 6265, Section
4.1.1](https://datatracker.ietf.org/doc/html/rfc6265#section-4.1.1), a
quoted cookie value must have an opening and closing double quote:
``` abnf
cookie-value = *cookie-octet / ( DQUOTE *cookie-octet DQUOTE )
```
A standalone double quote does not satisfy either alternative.
A minimal fix would be to check that the value has at least two
characters before stripping quotes:
``` ts
if (
  cookieValue.length >= 2 &&
  cookieValue.startsWith('"') &&
  cookieValue.endsWith('"')
) {
  cookieValue = cookieValue.slice(1, -1)
}
```
This preserves valid empty quoted values while preventing a standalone
quote from being accepted as an empty cookie value.
I can send PR if you want to fix this | PASS | recall 1.0, precision 1.0 | `src/utils/cookie.ts`, `src/utils/cookie.test.ts`, `src/helper/cookie/index.ts`, `src/helper/cookie/index.test.ts` |
| H2 | replay (3 files, issue) | `hono/jwt` rejects tokens whose header `typ` is not `"JWT"` (e.g. RFC 9068 `at+jwt` access tokens)

### What version of Hono are you using?
4.13.17 (also reproduced on main at 61f7c59e5024)
### What runtime/platform is your app running on? (with version if possible)
Node.js v26.13.0
### What steps can reproduce the bug?
`verify()` (as well as `verifyWithJwks()` and the `hono/jwt` / `hono/jwk` middlewares) rejects any token whose JOSE header includes a `typ` value other than `"JWT"`. OAuth 2.0 JWT access tokens conforming to [RFC 9068 Section 2.1](https://datatracker.ietf.org/doc/html/rfc9068#section-2.1) use `typ: "at+jwt"` (or `"application/at+jwt"`), and RFC 7519 Section 5.1 also allows case-insensitive `"jwt"`.
```js
import { Hono } from 'hono'
import { jwt, verify } from 'hono/jwt'
import { createHmac } from 'node:crypto'
const secret = 'shared-secret'
const b64u = (o) => Buffer.from(JSON.stringify(o)).toString('base64url')
const mk = (header, payload) => {
  const data = `${b64u(header)}.${b64u(payload)}`
  return `${data}.${createHmac('sha256', secret).update(data).digest('base64url')}`
}
const now = Math.floor(Date.now() / 1000)
const token = mk({ alg: 'HS256', typ: 'at+jwt' }, { sub: 'alice', exp: now + 3600 })
try {
  await verify(token, secret, 'HS256')
} catch (err) {
  console.log(`${err.name}: ${err.message}`)
}
const app = new Hono()
app.use('/api/*', jwt({ secret, alg: 'HS256' }))
app.get('/api/me', (c) => c.json({ ok: true }))
const res = await app.request('/api/me', { headers: { Authorization: `Bearer ${token}` } })
console.log('HTTP status:', res.status)
```
Run with `node repro.mjs`.
### What is the expected behavior?
`verify()` verifies the signature and returns the payload `{ sub: 'alice', exp: ... }`, and the `jwt()` middleware responds with HTTP `200`, matching how tokens without `typ` or with `typ: "JWT"` are handled.
### What do you see instead?
```text
JwtHeaderInvalid: jwt header is invalid: {"alg":"HS256","typ":"at+jwt"}
HTTP status: 401
```
### Additional information
In `src/utils/jwt/jwt.ts`, `isTokenHeader` checks `(!('typ' in objWithAlg) \|\| objWithAlg.typ === 'JWT')`, which rejects any other `typ` value before signature verification in both `verify` and `verifyWithJwks`.
Credit: https://ucsbplse.github.io/ | PASS | recall 0.67, precision 1.0 | `src/utils/jwt/jwt.ts`, `src/utils/jwt/jwt.test.ts`, `src/utils/jwt/types.ts`, `src/middleware/jwt/index.ts`, `src/middleware/jwt/index.test.ts` |
| H3 | replay (2 files, issue) | `hono/jsx/dom`: an `ErrorBoundary` that shows its fallback breaks when its parent re-renders

### What version of Hono are you using?
4.13.18 (same result on 4.13.7 and on `main` at f6fbaf0)
### What runtime/platform is your app running on? (with version if possible)
`hono/jsx/dom` on Node.js 22.22.2 with happy-dom 21.0.4. jsdom 31.0.0 gives the same output. I haven't tried a browser.
### What steps can reproduce the bug?
Render an `ErrorBoundary` whose child throws, so the fallback shows. Then re-render the component that renders the boundary, for example by setting its state. The child still throws.
The script below does this for one boundary, then for a list with one boundary per row: it removes the first row, then reorders the rest. Each case also runs with nothing throwing, as a control.
```js
// node repro.mjs   (deps: hono, happy-dom)
import { Window } from 'happy-dom'
import { jsx, render, useState, ErrorBoundary } from 'hono/jsx/dom'
globalThis.document = new Window().document
process.on('unhandledRejection', (e) => console.log(`  unhandled rejection: ${e}`))
const tick = () => new Promise((r) => setTimeout(r, 10))
const Row = ({ label, fail }) => {
  if (fail) throw new Error(`boom ${label}`)
  return jsx('li', {}, label)
}
const boundary = (label, fail, key) =>
  jsx(ErrorBoundary, { key, fallback: jsx('li', {}, `caught ${label}`) }, jsx(Row, { label, fail }))
// 1. One boundary; its parent re-renders.
async function single(fail) {
  console.log(`\n# single boundary, ${fail ? 'child throws' : 'control (nothing throws)'}`)
  let setCount
  const App = () => {
    const [count, set] = useState(0)
    setCount = set
    return jsx('ul', {}, jsx('li', {}, `count ${count}`), boundary('x', fail))
  }
  const root = document.createElement('div')
  render(jsx(App, {}), root)
  console.log(`  initial    ${root.innerHTML}`)
  for (const n of [1, 2]) {
    setCount(n)
    await tick()
    console.log(`  count=${n}    ${root.innerHTML}`)
  }
}
// 2. A list with one boundary per row; remove the first row, then reorder.
async function list(keyed, fail) {
  console.log(`\n# list, ${keyed ? 'keyed' : 'unkeyed'}, ${fail ? '"b" throws' : 'control (nothing throws)'}`)
  let setItems
  const App = () => {
    const [items, set] = useState(['a', 'b', 'c'])
    setItems = set
    return jsx('ul', {}, items.map((item) => boundary(item, fail && item === 'b', keyed ? item : undefined)))
  }
  const root = document.createElement('div')
  render(jsx(App, {}), root)
  console.log(`  [a,b,c]    ${root.innerHTML}`)
  for (const items of [['b', 'c'], ['c', 'b']]) {
    setItems(items)
    await tick()
    console.log(`  [${items}]      ${root.innerHTML}`)
  }
}
await single(false)
await single(true)
for (const keyed of [false, true]) {
  await list(keyed, false)
  await list(keyed, true)
}
```
### What is the expected behavior?
Each step should look like a first render of the same state: one fallback element where the child throws, everything else updated, and no er | **FAIL** | recall 0.5, precision 1.0 | `src/jsx/dom/render.ts`, `src/jsx/dom/components.ts`, `src/jsx/dom/index.ts`, `src/jsx/dom/context.ts`, `src/jsx/dom/components.test.tsx` |
| H4 | replay (5 files, issue) | Async function component returning null, false, or a number fails to render

### What version of Hono are you using?
4.13.13 (also reproducible on `main` at 5ca49b07 and on v4.12.0)
### What runtime/platform is your app running on? (with version if possible)
Node.js v26.7.0 (runtime independent)
### What steps can reproduce the bug?
An async function component that returns `null` (or `false`, `undefined`, or a number) breaks rendering.
```tsx
import { Hono } from 'hono'
const app = new Hono()
const Maybe = async ({ show }: { show: boolean }) => (show ? <p>hi</p> : null)
app.get('/', (c) => c.html(<div><Maybe show={false} /></div>))
export default app
```
With streaming:
```tsx
import { Suspense, renderToReadableStream } from 'hono/jsx/streaming'
const stream = renderToReadableStream(
  <Suspense fallback={<p>loading</p>}>
    <Maybe show={false} />
  </Suspense>
)
```
### What is the expected behavior?
`<div></div>`, the same as a sync component that returns `null`. In the Suspense case, the fallback should be replaced with empty content.
### What do you see instead?
- `c.html(...)` responds with `500 Internal Server Error`:
  - `null` / `undefined`: `TypeError: Cannot read properties of null (reading 'callbacks')` / `(reading 'isEscaped')`
  - `false` / a number: `TypeError: str.search is not a function`
- With `<Suspense>` + `renderToReadableStream`, the output stays at `<template id="H:0"></template><p>loading</p>` and an unhandled promise rejection is raised.
### Additional information
`resolveFunctionComponentResult` in `src/jsx/base.ts` returns resolved values that are not a string, an array, or a `JSXNode` as they are, and `stringBufferToString` in `src/utils/html.ts` then fails on them. The sync path (`JSXFunctionNode#toStringToBuffer`) already skips boolean/nullish results and stringifies numbers. #5179 handled arrays here, but not these values. | **FAIL** | recall 0.4, precision 0.67 | `src/jsx/base.ts`, `src/jsx/streaming.ts`, `src/jsx/streaming.test.tsx`, `src/jsx/base.test.tsx`, `src/utils/html.ts` |
| H5 | replay (3 files, issue) | `hono/jsx`: ref objects are rendered as `ref="[object Object]"` in SSR

### What version of Hono are you using?
4.13.13 (also reproduced on main at `33622444`)
### What runtime/platform is your app running on? (with version if possible)
Node.js 24. It is server-side rendering, so it should not depend on the runtime.
### What steps can reproduce the bug?
When a ref created with `useRef()` is passed to an element and rendered on the server, `ref` is output as an attribute.
```tsx
const App = () => {
  const ref = useRef(null)
  return <a ref={ref} href='/'>x</a>
}
console.log((<App />).toString())
```
A function ref (`ref={(el) => {}}`) is not output.
### What is the expected behavior?
`<a href="/">x</a>`. Same as React, refs should not appear in the server HTML.
### What do you see instead?
`<a ref="[object Object]" href="/">x</a>`
### Additional information
- For function values, only `on*` and `ref` are ignored. But an object value is turned into a string as is.
- A possible fix with tests: https://github.com/ashunar0/hono/commit/e23132fa2a548231990ccd84cab5587295eb4e0e . It skips `ref` like `children`, whatever the value type is. | **FAIL** | recall 0.33, precision 0.5 | `src/jsx/base.ts`, `src/jsx/base.test.tsx`, `src/jsx/utils.ts`, `src/jsx/intrinsic-element/components.ts`, `src/jsx/intrinsic-element/components.test.tsx` |
| H6 | replay (2 files, issue) | CookieConstraint type still matches `__Secure-` / `__Host-` case-sensitively

### What version of Hono are you using?
`main` (c0fd46eb, after #5608)
### What runtime/platform is your app running on? (with version if possible)
Any. This is a TypeScript type issue.
### What steps can reproduce the bug?
Follow-up to #5581. #5608 made the runtime prefix checks case-insensitive, but the `CookieConstraint` type in `src/utils/cookie.ts` still uses case-sensitive template literals (`` Name extends `__Secure-${string}` ``), so lowercase/mixed-case prefixes skip the type constraints:
```ts
import { serialize } from 'hono/utils/cookie'
serialize('__secure-sid', 'v', { path: '/' }) // no type error, throws at runtime
serialize('__host-sid', 'v', { secure: true, path: '/', domain: 'example.com' }) // no type error, throws at runtime
```
### What is the expected behavior?
A type error, the same as for `__Secure-sid` / `__Host-sid`.
### What do you see instead?
It type-checks, then throws `__Secure- Cookie must have Secure attributes` / `__Host- Cookie must not have Domain attributes`.
### Additional information
Possible fix: match on `Lowercase<Name>` (`` Lowercase<Name> extends `__secure-${string}` ``, etc.). I have it with `@ts-expect-error` tests here: https://github.com/amuif/hono/compare/main...amuif:hono:fix/cookie-prefix-type-case-insensitive | **FAIL** | recall 0.5, precision 1.0 | `src/utils/cookie.ts`, `src/utils/cookie.test.ts`, `src/helper/cookie/index.ts`, `src/helper/cookie/index.test.ts` |
| H7 | replay (2 files, issue) | req.query(key) matches across query separators inside the requested key

### What version of Hono are you using?
4.13.14; current main 17ad0e21f5a91c939eeafa3df05793a8ea60f016
### What runtime/platform is your app running on? (with version if possible)
Node.js v24.22.1 on Windows
### What steps can reproduce the bug?
From current `main` (`17ad0e21f5a91c939eeafa3df05793a8ea60f016`), run this public-API probe (the test import below is from `src/utils`):
```ts
import { Hono } from '../hono'
const app = new Hono()
app.get('/', (c) => c.json({
  amp: c.req.query('a&b') ?? null,
  equals: c.req.query('a=b') ?? null,
  ampMany: c.req.queries('a&b') ?? null,
  equalsMany: c.req.queries('a=b') ?? null,
  all: c.req.query(),
}))
for (const url of ['/?a&b=3', '/?a=b=3', '/?a%26b=3', '/?a%3Db=3']) {
  console.log(url, await (await app.request(url)).json())
}
```
The encoded URLs are controls where `a&b` or `a=b` really is one key.
### What is the expected behavior?
For `/?a&b=3`, `c.req.query('a&b')` should be absent, because the query has separate `a` and `b` keys. For `/?a=b=3`, `c.req.query('a=b')` should also be absent, because the query has one `a` key whose value is `b=3`. This should agree with `c.req.queries(key)`, `c.req.query()`, and `URLSearchParams.get(key)`. The encoded controls should return `3` for their respective keys.
### What do you see instead?
`/?a&b=3`: `query('a&b')` returns `3`, while `queries('a&b')` is undefined and `query()` returns `{ a: '', b: '3' }`.
`/?a=b=3`: `query('a=b')` returns `3`, while `queries('a=b')` is undefined and `query()` returns `{ a: 'b=3' }`.
`/?a%26b=3` and `/?a%3Db=3` correctly return `3` for the encoded key.
### Additional information
The single-key fast path in `src/utils/url.ts` searches for the literal key substring after `?` or `&` and checks only the character after the requested key. It does not reject an unescaped `&` or `=` inside the requested key, so it can match across query syntax. This is distinct from the encoded duplicate-order behavior discussed in #5580. | PASS | recall 1.0, precision 1.0 | `src/utils/url.ts`, `src/utils/url.test.ts`, `src/request.test.ts`, `src/request.ts`, `src/hono.test.ts` |

H4 missed: `src/helper/html/index.test.ts`, `src/jsx/index.test.tsx`

H5 missed: `src/jsx/index.test.tsx`, `src/jsx/jsx-runtime.test.tsx`
