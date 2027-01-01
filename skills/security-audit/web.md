# Web controls

Follow the deployed request path through the framework and proxy. Use local code, sanitized configuration and existing tests with synthetic data.

## Browser

- For user text rendered in a page, identify the output context and any template escaping or sanitization. Check that ordinary text displays correctly and markup intended as text stays literal.
- For cookie sessions, compare cookie scope and security attributes with the supported sign-in flow. Check whether the browser would send the cookie to the intended host and withhold it from unrelated sibling applications.

## HTTP

- For state changes authenticated by cookies, trace request integrity checks through middleware and route exemptions. Look for an accepted legitimate update and no mutation when required proof is missing.
- For credentialed cross-origin reads, compare response headers for an allowed origin and an unrelated origin. Check cache behavior if the headers vary by origin.
- For uploads, follow validation through storage and download authorization. Compare a permitted download with a denied request from another tenant.

## PHP

- Where a handler expects a scalar, check how the request parser and validator handle an array. Look for rejection before persistence and acceptance of valid input.
- For object updates, trace the resolved record through framework policies or scoped queries. Check that an authorized editor can save and an unrelated account cannot change the record.
