# What Game.exe asks of Direct3D 8

Phase 3's list for Phase 4. It comes from a run of `Game.exe` 1.037 on the
host's Direct3D 8 (`src/host/d3d8.c` on Metal, from jpog-recomp):

```
build-macos/cncr --game GAME --run --headless --windowed --frames 40000 --verbose
```

That's 43 seconds of wall clock (a headless run isn't paced), and covers the
start-up and the two intro movies, `EA_WW.BIK` and `R_Intro.BIK`, each
drawn as a textured quad. The front end and a level aren't in it yet:
there's no input in a headless run to get past the movies.

## Start-up

| Call | Count | What for |
|---|---|---|
| `GetAdapterCount`, `GetAdapterIdentifier` | 1, 3 | the adapter, matched by name against the registry's `RenderDeviceName` (`src/host/registry.c`) |
| `GetDeviceCaps` | 2 | |
| `GetAdapterModeCount`, `EnumAdapterModes`, `GetAdapterDisplayMode` | 1, 23, 1 | the display modes, for the options menu |
| `CheckDeviceFormat` | 134 | every texture and render-target format W3D knows (below) |
| `CheckDepthStencilMatch` | 1 | |
| `CreateDevice` | 1 | 800x600, `X8R8G8B8` (22), depth format 71 (`D24X8`), windowed, `D3DCREATE_SOFTWARE_VERTEXPROCESSING` (0x80) |

**Formats answered "no"** (fine as they are: W3D picks from what it's
offered). As textures: `R3G3B2` (27), `A8R3G3B2` (29), `X4R4G4B4` (30), the
palettised `A8P8` and `P8` (40, 41), `A4L4` (52), and the bump formats
`L6V5U5` and `X8L8V8U8` (61, 62). As render targets: `R8G8B8`, `X1R5G5B5`,
`A1R5G5B5`, `A4R4G4B4`, `A8`, `L8`, `A8L8`, `V8U8`, and DXT1–5.

## Each frame, during the movies

Per frame, roughly: `BeginScene`, `Clear`, 5 `SetViewport`, 10
`SetTransform` and 2 `GetTransform`, 4 `SetRenderState`, a `SetMaterial`, 2
dynamic vertex-buffer `Lock`/`Unlock`, then `SetStreamSource`,
`SetVertexShader` (an FVF), `SetIndices` and `DrawIndexedPrimitive` twice,
`EndScene` and `Present`. The movie frame goes into a texture through
`LockRect`/`UnlockRect` (642 times in 40,000 frames, at the movie's own rate).

| Call | Count in 40,000 frames |
|---|---|
| `SetTransform` | 399,970 |
| `SetViewport` | 199,987 |
| `SetRenderState` | 160,014 |
| vertex/index buffer `Lock`, `Unlock` | 159,990 each |
| `GetTransform` | 79,994 |
| `SetStreamSource`, `SetVertexShader`, `SetIndices` | 79,994 each |
| `DrawIndexedPrimitive` | 79,992 |
| `BeginScene`, `EndScene`, `Present` | 40,000 each |
| `Clear` | 39,999 |
| `SetMaterial` | 39,997 |
| surface `GetDesc` | 1,965 |
| surface `LockRect`, `UnlockRect` | 1,372 each |
| texture `LockRect`, `UnlockRect`, `GetLevelDesc` | 642, 642, 641 |
| `SetTextureStageState` | 29 |
| `GetDeviceCaps`, `GetDirect3D`, `GetDisplayMode` | 8, 6, 6 |
| `CreateTexture`, `CreateImageSurface`, `SetGammaRamp` | 6 each |
| `CreateIndexBuffer`, `CreateVertexBuffer`, `SetTexture` | 3, 1, 2 |

No vertex or pixel shaders were created: everything so far is fixed
function. Nothing failed, and no method was missing.

## Not covered yet

The front end's menus, a level's world (terrain, models with several
texture stages, the sky), the HUD, and the pause and options screens. Those
need input to reach, which is Phase 5's (DirectInput 8), or a way to start a
level straight away. EA's source for W3D (`Code/ww3d2`) shows what to
expect: everything drawn with `DrawIndexedPrimitive` (it never calls
`DrawPrimitive`), several texture stages set up with
`SetTextureStageState`, and `SetRenderTarget` for render-to-texture. It
creates no vertex or pixel shaders anywhere, so Direct3D 8's fixed function
(`src/host/ff.c`) is the whole of it.
