# Lumi Camera Vietnamese Voice Prompts (`/lumi/prompts/`)

Optional pre-recorded Vietnamese voice prompt files (8 kHz, mono, G.711 A-law raw `.pcma`,
~8 KB/sec). Keep the full pack under **250 KiB** total to preserve NOR SquashFS headroom.

When a `.pcma` file is absent, `ipc-stream-core` automatically falls back to a distinct
synthesized tone/melody through the Speaker Arbiter (`Alarm > Talkback > Chime`).

## Supported Prompt IDs

| File | Trigger / Meaning (Tiếng Việt) | Speaker Priority |
| :--- | :--- | :---: |
| `boot_ok.pcma` | Khởi động hoàn tất | `Chime` |
| `wifi_waiting.pcma` | Đang chờ kết nối Wi-Fi | `Chime` |
| `wifi_connected.pcma` | Đã kết nối Wi-Fi thành công | `Chime` |
| `network_lost.pcma` | Mất kết nối mạng | `Chime` |
| `factory_reset.pcma` | Đang khôi phục cài đặt gốc | `Chime` |
| `sd_error.pcma` | Lỗi thẻ nhớ, vui lòng kiểm tra hoặc định dạng lại | `Chime` |
| `chime.pcma` | Âm báo / tìm camera | `Chime` |
| `siren.pcma` | Còi báo động xua đuổi | `Alarm` (preempts Talkback) |

## Convert WAV/MP3 to `.pcma`

```sh
ffmpeg -i input.wav -ar 8000 -ac 1 -f alaw boot_ok.pcma
```
