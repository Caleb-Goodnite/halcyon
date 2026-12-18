; Terminal: Mac shortcuts. ⌘C and ⌘V arrive as Control-Insert and Shift-Insert
; (/etc/keyd/halcyon-mac), so Control-C still stops a command, as on a Mac.
; ⌘T ⌘N ⌘W ⌘F ⌘A ⌘K are changed to Terminal's own keys while Terminal is in front (halcyon-agent).
(gtk_accel_path "<Actions>/terminal-window/copy" "<Primary>Insert")
(gtk_accel_path "<Actions>/terminal-window/paste" "<Shift>Insert")
(gtk_accel_path "<Actions>/terminal-window/paste-selection" "")
(gtk_accel_path "<Actions>/terminal-window/reset-and-clear" "<Primary><Shift>k")
