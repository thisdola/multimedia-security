# Threat model

Describes the code as it is today.

## What we protect

| Asset | Meaning |
|---|---|
| Pictures in transit | Only the viewer sees them, and they arrive unchanged |
| The camera | Only someone allowed can turn it on and watch |
| Saved pictures | It should be possible to tell if one is genuine (the project goal) |
| `secret.key` | Whoever has it can watch the camera |
| `signing.key` | Whoever has it can make pictures that pass as genuine |
| Availability | The viewer can get pictures when they want them |

## Assumptions

- The server and client computers are not compromised.
- `secret.key` is 32 random bytes made by the server. It and `signing.pub` are copied
  by a safe route.
- The attacker can read this source code. Nothing relies on the code being hidden.

## Data flow

    camera -> server -> [ network: untrusted ] -> client -> saved file
              (secret.key)                       (secret.key)

## Threats

| # | Attacker | Attack | Today | Open gap |
|---|---|---|---|---|
| T1 | Listens on the network | Reads pictures | **Stopped.** AES-256-GCM. A new Diffie-Hellman key per connection, so a `secret.key` stolen later does not open recorded traffic | Picture sizes and timing are visible |
| T2 | Sits in the middle | Poses as either side | **Stopped.** The handshake fails without `secret.key` | |
| T3 | Sits in the middle | Changes, replays or reorders pictures | **Stopped.** GCM tag and picture number; a new key per connection | |
| T4 | Sits in the middle | Delays pictures, so old ones look live | **Visible.** The capture time is signed, and the client warns when a picture is over 30 s old | A warning only, and it needs both clocks to be right |
| T5 | Stranger on the network | Keeps the server busy so the viewer cannot connect | **Partly stopped.** The whole handshake must finish within 10 s | One client at a time, so many repeated connections can still delay the viewer |
| T6 | Stranger on the network | Floods it with handshakes | **Partly stopped.** X25519 makes each one cheap | No limit on how often one address may connect |
| T7 | Has a copy of `secret.key` | Watches the camera, or sends fake pictures to the viewer | Fake pictures **stopped**: the client requires the server's signature. Watching is **not stopped** | One shared secret; no per-viewer keys, no way to revoke one |
| T8 | Has a saved picture | Edits it and presents it as genuine | **Stopped.** The signature fails for anyone checking with `signing.pub`. With `secret.key`, the changed blocks are marked (`tamper.md`) | Only as trustworthy as the way `signing.pub` was handed over |
| T9 | Has any picture, or none | Passes a fake off as from this camera | **Stopped** for the signature, which needs `signing.key`. **Not stopped** for the robust watermark: it can be copied from one genuine picture onto any other with no key and no visible change | Never treat the robust watermark as evidence |
| T10 | Has a saved picture | Removes the watermark | **Partly stopped.** Survives JPEG, noise, blur and resizing (`watermarks.md`) | Cropping or shifting loses it. Anyone who knows the method can also overwrite it |

`secret.key`, `signing.key`, `Downloads/` and `filename.png` are ordinary unencrypted
files, protected only by the computer's own file permissions. Whoever copies `signing.key`
can sign anything, and past capture times cannot then be trusted either.

The signature covers pixels and capture time, not other PNG settings (such as colour
profile) that can change how a viewer renders the picture.

## Dashboard

It listens on `127.0.0.1` only, refuses requests addressed to any other host name, accepts
uploads only from its own page, and limits their size. It has no password, so **any user or
program on the viewer's computer can see the latest picture and the event log**.

## Movement history

Saved pictures are ordinary unencrypted files. Each one's signature shows it is genuine and
when it was taken, but **nothing shows that the set is complete**: anyone with access to the
viewer's computer can delete pictures without leaving a trace.

The "Person", "Cat", "Dog" and "Car" labels are a model's guess, kept in unsigned text files.
It can be wrong or be fooled on purpose, and the files can be edited. Look at the pictures.

## Out of scope

- Malware or another user with access to either computer.
- Faking what is in front of the camera, or replacing the camera.
- Cutting the network.

## Which check to trust

- **Signature:** the only proof of origin that works for outsiders. It breaks on any change.
- **Tamper map:** shows where a picture was edited. For holders of `secret.key`.
- **Robust watermark:** survives re-saving as JPEG, but is the same in every picture and
  can be copied. It is not evidence. Making it proof would mean tying it to each picture's
  content, which is not done.
