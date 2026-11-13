# SQ-5 and conversational integration boundaries

Verified documentation review: 2026-11-13. Hardware performance and installed firmware remain unverified.

## SQ-5 evidence and capability matrix

Official [SQ USB documentation](https://support.allen-heath.com/hc/en-gb/articles/45947079593105-SQ-SQ-Drive-and-USB-B) specifies 32-in/32-out USB-B at 48 or 96 kHz, Windows ASIO/WDM installation and fully assignable patching. SQ USB outputs feed computer inputs; USB inputs receive computer outputs. WDM system audio uses only channels 1/2, while all 32 channels require ASIO with compatible software. SoundPilot does not assume the installed PortAudio/sounddevice build exposes ASIO; inspect actual available inputs before requesting channels. SQ-Drive capacity is different from USB-B. Never change console routing for a virtual test.

Official [SQ-5 resource downloads](https://www.allen-heath.com/hardware/sq/sq-5/resources/) list current Windows driver platform support; verify the exact installer/OS/architecture rather than relying on an older troubleshooting page. Driver installation and real capture have not been performed here.

| Capability | Official evidence / v0.9 position |
| --- | --- |
| USB MIDI / Ethernet MIDI | [SQ MIDI V1.6 protocol](https://support.allen-heath.com/hc/en-gb/articles/47793519540497-SQ-MIDI-Protocol-Firmware-V1-6), updated 2026-07-07, describes USB-B and TCP port 51325. MIDI/DAW strips differ from core mixer parameters. |
| Levels, mutes, pan/balance and mix assignment | Documented NRPN parameter families; the fader law matters. Specific “get” requests are documented for the listed parameters. They are not implemented/transmitted in v0.9. |
| Analog preamp, phantom, EQ, dynamics and full routing | Support is not established by that protocol's exposed parameter families. Do not infer control from MixPad features or CQ/Qu capabilities. No guessed addresses or command encoder. |
| Full state readback | Unimplemented. Passive traffic is incomplete and cannot identify the console or reconstruct its current patch. |
| Firmware | SQ V1.6 protocol is the reviewed family. SQ+ V2 documentation is a distinct target. No actual firmware compatibility has been validated. |
| Physical writes | Always refused by the adapter. No physical MIDI send path exists. |

`integrations/sq5_readonly.py` is a capability boundary around the existing passive observer:

```powershell
python -m integrations.sq5_readonly
python -m integrations.sq5_readonly --passive-host 192.168.1.50 --seconds 2
```

The first command is a local mock. The second is an explicit on-site read-only TCP observation to a numeric private address, not an automatic scan; use the actual console address only when appropriate. It sends no application MIDI messages, returns a bounded raw preview and does not decode a verified state. It never arms anything. No hardware connection was exercised in development.

The virtual adapter remains `mixing/adapter.py`: its model firmware and capabilities are simulation identities, not SQ firmware compatibility. Future adapters must prove device identity, firmware/parameter maps, readback, permissions, state conflicts, watchdogs and rollback separately. Yamaha, Behringer and Midas remain future adapter targets.

## Optional conversational foundation

Official OpenAI documentation reviewed:

- [MCP server construction and tool annotations](https://developers.openai.com/plugins/build/mcp-server)
- [Plugin guidelines](https://developers.openai.com/plugins/plugin-guidelines)
- [Authentication](https://developers.openai.com/plugins/build/auth)

Annotations describe behavior; they do not confer authority or replace server-side checks. A remotely exposed integration needs authenticated requests, appropriate scopes, resource/audience validation and the documented OAuth/PKCE flow. No remote tunnel, public MCP endpoint, account connection or physical action is enabled by this milestone.

The implemented `integrations/mcp_readonly.py` is a **local stdio JSON-RPC MCP mock** supporting initialize (protocol 2025-03-26), ping, tools/list and two read-only fixture tools. They have explicit readOnly/destructive/open-world annotations. Unknown tools/arguments are refused. It reads an explicitly supplied local fixture or built-in mock data, never the real workspace automatically. It cannot start workflows, call a mixer, play audio, or issue network requests.

```powershell
python -m integrations.mcp_readonly
```

For a local protocol smoke check, send one JSON request per line on stdin. For example:

```json
{"jsonrpc":"2.0","id":1,"method":"initialize","params":{"protocolVersion":"2025-03-26","capabilities":{},"clientInfo":{"name":"local-test","version":"1"}}}
{"jsonrpc":"2.0","id":2,"method":"tools/list"}
{"jsonrpc":"2.0","id":3,"method":"tools/call","params":{"name":"soundpilot_status","arguments":{}}}
```

An optional `--fixture sanitized-status.json` accepts an operator-curated JSON object with `status` and `setup_summary` keys. Sanitize that file before sharing with a client; the tool returns its selected data. This is not a live ChatGPT connection or a production authentication implementation. No OpenAI API key or cloud connection is needed for local SoundPilot operation. Any future action-capable conversational integration must submit a typed request to the same independent local safety controller; model text must never become a transport command.
