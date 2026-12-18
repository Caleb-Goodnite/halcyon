; Halcyon's shortcuts in Files, in addition to Thunar's own. ⌘ (the key beside the space bar)
; sends Control to apps (/etc/keyd/halcyon-mac), so these are written with <Primary>.
; Space: Quick View of the selected files (like the Mac's Finder).
(gtk_accel_path "<Actions>/ThunarActions/uca-action-halcyon-quickview" "space")
; ⌘I: Get Info (the file's properties).
(gtk_accel_path "<Actions>/ThunarStandardView/properties" "<Primary>i")
; ⌘Delete: move to the Trash.
(gtk_accel_path "<Actions>/ThunarActionManager/move-to-trash" "<Primary>BackSpace")
; ⇧⌘N: new folder.
(gtk_accel_path "<Actions>/ThunarStandardView/create-folder" "<Primary><Shift>n")
; ⌘↑: the folder this one is in (⌘↑ arrives as Control-Home).
(gtk_accel_path "<Actions>/ThunarWindow/open-parent" "<Primary>Home")
