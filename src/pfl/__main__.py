from __future__ import annotations

import uvicorn


def main() -> None:
    # Default to 8000 to match common local dev expectations and avoid port
    # conflicts. UI can point to this via VITE_API_BASE_URL.
    uvicorn.run("pfl.api:app", host="0.0.0.0", port=8000, reload=True)


if __name__ == "__main__":
    main()
