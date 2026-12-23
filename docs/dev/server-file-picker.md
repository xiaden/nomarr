# FolderPicker component

`ui/src/ui/FolderPicker.tsx` lets the user browse folders under the music
library root on the Nomarr server and pick one. It is used by the library setup
form (`ui/src/areas/pipeline/Setup.tsx`).

## Usage

```tsx
import { FolderPicker } from "@/ui/FolderPicker";

const [folder, setFolder] = useState("");

<FolderPicker value={folder} onChange={setFolder} />
```

| Prop | Type | Description |
| --- | --- | --- |
| `value` | `string` | Current folder, relative to the music root. `""` is the root itself. |
| `onChange` | `(path: string) => void` | Called with the new relative path when the user opens a folder or goes up. |

## Behavior

- Lists sub-folders only; files returned by the backend are filtered out.
- Clicking a folder navigates into it and selects it (`onChange`); "Up" selects the parent.
- Shows loading, error and empty ("No sub-folders") states.
- Paths are always relative to the music root; absolute server paths are never shown.

## Backend endpoint

**GET** `/api/web/file-system/list?path=<relative_path>` (`nomarr/interfaces/api/web/fs_if.py`)

- Authentication: session required.
- `path` (query, optional): path relative to the configured `library_root`.
- Response: `{ "path": string, "entries": [{ "name": string, "is_dir": boolean }] }`, directories first, then alphabetical.
- Errors: 503 when `library_root` is not configured, 404 when the path does not exist, 403 when the folder is not readable, 400 when it is not a directory or tries to leave the library root.
- Paths are resolved and validated against the library root (`resolve_library_path` in `nomarr/helpers/files_helper.py`).
