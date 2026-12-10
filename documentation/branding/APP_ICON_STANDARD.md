# LCR Research Hub — app icon

Originals: `design/branding/app-icon/`. Runtime derivatives: `public/assets/branding/app-icon/` under the app root. Existing assets remain intact. Inventory: `APP_ICON_INVENTORY.json`.

Based on ResearchFlow's working PNG favicon, apple-touch-icon and manifest integration. PNG 32/48 for tabs, 180 for Apple touch, 192/512 for Android, separate opaque maskable 512, ICO fallback. HTML uses Vite `%BASE_URL%`; manifest URLs resolve relative to the manifest. Existing launch/display settings are preserved. New manifests keep browser navigation; no service worker or offline caching is introduced.

Version filenames on artwork changes. Validate image dimensions/decoding, manifest targets, built HTML base paths and deployment. A saved Android shortcut can retain its old bitmap: remove that shortcut and add it again from the published app to test. This does not require deleting app data or signing out.

Rollback: revert the icon commit. All original artwork and previous icon files are preserved. Physical-device appearance remains for the owner to confirm.
