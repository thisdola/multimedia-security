# Threat model

Describes the code as it is today.

## What we protect

| Asset | Meaning |
|---|---|
| Pictures in transit | Only the viewer sees them, and they arrive unchanged |
| The camera | Only someone allowed can turn it on and watch |
| Saved pictures | It should be possible to tell if one is genuine (the project goal) |
| `secret.key` | Whoever has it can watch the camera or pose as it |
| Availability | The viewer can get pictures when they want them |

## Assumptions

- The server and client computers are not compromised.
- `secret.key` is 32 random bytes made by the server and copied by a safe route.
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
| T4 | Sits in the middle | Delays pictures, so old ones look live | **Not stopped** | No capture time in the picture |
| T5 | Stranger on the network | Keeps the server busy so the viewer cannot connect | **Partly stopped.** The whole handshake must finish within 10 s | One client at a time, so many repeated connections can still delay the viewer |
| T6 | Stranger on the network | Floods it with handshakes (about 1 s of work each) | **Not stopped** | X25519 makes each one far cheaper |
| T7 | Has a copy of `secret.key` | Watches the camera, or sends fake pictures to the viewer | **Not stopped** | One shared secret; no per-viewer keys, no way to revoke one |
| T8 | Has a saved picture | Edits it and presents it as genuine | **Stopped** against anyone without `secret.key`: `verify.py` marks the changed blocks (`tamper.md`) | Checking needs `secret.key`, which also allows forging. No proof for outsiders |
| T9 | Has any picture, or none | Puts our watermark on a fake picture | **Mostly stopped.** Placing the mark needs `secret.key` | Anyone with `secret.key` can. Copying the mark from a real picture onto a fake one has not been tested |
| T10 | Has a saved picture | Removes the watermark | **Partly stopped.** Survives JPEG, noise, blur and resizing (`watermarks.md`) | Cropping or shifting the picture loses it |

`secret.key`, `Downloads/` and `filename.png` are ordinary unencrypted files, protected
only by the computer's own file permissions.

## Out of scope

- Malware or another user with access to either computer.
- Faking what is in front of the camera, or replacing the camera.
- Cutting the network.

## What this changes in the plan

- **A watermark alone cannot prove a picture is genuine** (T8, T9). Marks are placed with
  a secret key, including the tamper map. The proof of origin is the
  signature (milestone 7):
  the server keeps the private key, and anyone can check with the public key.
- A signature breaks when a picture is re-saved as JPEG. The robust watermark covers that
  case, so the two work together.
- T4: put the capture time inside the signed data (milestone 7).
