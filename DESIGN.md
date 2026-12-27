# Qurate visual system

## Direction

Qurate is a data workspace for analysts and teams. The public site pairs a white editorial panel with an azure sky, a vintage computer and ASCII cloud contours. The chart and table preview uses a demo workspace. The application keeps the typography and blue palette, with flat surfaces for dense reading.

## Colors

- The public site uses white panels, azure framing `#2072ac` and ink `#031126`.
- The workspace uses navy `#07162b` on cool white `#f7fafc`. Dark mode uses sky blue `#83c9ef` on deep navy `#06172e`.
- Warning and destructive states retain explicit labels and icons, not color alone.

## Typography

- Geist is the interface face. Geist Mono sets the uppercase hero and technical labels. Instrument Serif Italic marks the conversational phrase. All three are bundled locally.
- Display text is large and compact; tables use tabular numerals and clear column labels.

## Components

- The mark connects five squares and appears beside the lowercase qurate. wordmark. The favicon uses its inverse on navy.
- Conversation results render as text, sortable table, or graph. Destructive confirmations show the exact SQL and a separate email code step.
- Saved dashboards show one live query result and a Refresh data control.
- Inputs have visible labels and focus rings; empty and failed states explain the next action.

## Identity

- The mark is three rising data bars. The favicon and landing mark share this shape.

## Layout

- Public pages use an editorial edge grid with generous space and strong section dividers.
- The landing's first screen holds one product proposition, primary action, and the cloud artwork and a user-controlled workflow guide.
- The dashboard uses a narrow workspace sidebar, one conversation column, and task-focused empty actions.
- Forms use direct labels, a single primary submit action, and plain error messages.

## Interaction

- The sky appears once on load. The workflow steps change on demand and announce their position.
- The product preview's chart/table switch flips and reveals the result in 3D and remains keyboard operable.
- Buttons acknowledge presses with a short downward movement.
- `prefers-reduced-motion` removes scene movement and leaves all content available.
- Destructive history clearing requires confirmation. Dropping a table or deleting every row requires an emailed owner code.

## Product truth

Show proposed launch prices and allowances as previews during beta. Display a test banner in sandbox mode. Use the verified billing state for paid access and usage. Keep SSO and customer proof out of the interface until verified. The current app has personal and team databases with owner/admin/member invitation roles and table/column access controls. Non-owners work through assigned views. Team membership is included on both plans. Row-level policy controls remain future work.
