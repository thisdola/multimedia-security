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
| T5 | Stranger on the network | Keeps the server busy so the viewer cannot connect | **Not stopped.** One client at a time, and the timeout restarts with every byte received (tested) | Needs a time limit for the whole handshake |
| T6 | Stranger on the network | Floods it with handshakes (about 1 s of work each) | **Not stopped** | X25519 makes each one far cheaper |
| T7 | Has a copy of `secret.key` | Watches the camera, or sends fake pictures to the viewer | **Not stopped** | One shared secret; no per-viewer keys, no way to revoke one |
| T8 | Has a saved picture | Edits it and presents it as genuine | **Not stopped.** Nothing checks saved pictures | No signature, no tamper map |
| T9 | Has any picture, or none | Puts our watermark on a fake picture | **Not stopped.** The label and method are public | The watermark must depend on a key |
| T10 | Has a saved picture | Removes the watermark | **Not stopped.** JPEG, resizing or noise destroys it (`baseline.md`) | Needs a robust watermark |

`secret.key`, `Downloads/` and `filename.png` are ordinary unencrypted files, protected
only by the computer's own file permissions.

## Out of scope

- Malware or another user with access to either computer.
- Faking what is in front of the camera, or replacing the camera.
- Cutting the network.

## What this changes in the plan

- **A watermark alone cannot prove a picture is genuine** (T9). Milestones 4 and 6 must
  place the marks using a secret key. The proof of origin is the signature (milestone 7):
  the server keeps the private key, and anyone can check with the public key.
- A signature breaks when a picture is re-saved as JPEG. The robust watermark covers that
  case, so the two work together.
- T5 is a small fix that can be made at any time.
- T4: put the capture time inside the signed data (milestone 7).
