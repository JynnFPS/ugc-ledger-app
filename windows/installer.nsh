; Windows can hold on to the app's file for a moment after it closes (its virus scan does this). The uninstaller
; would skip that file and leave it behind, so take it out first and keep trying for up to 15 seconds.
; Not during an update: there, the old version has to stay whole until the new one is in.
!macro customUnInstall
  ${ifNot} ${isUpdated}
    StrCpy $R8 0
    ledger_again:
      ClearErrors
      Delete "$INSTDIR\${APP_EXECUTABLE_FILENAME}"
      IfErrors 0 ledger_gone
      IntOp $R8 $R8 + 1
      IntCmp $R8 30 ledger_gone 0 ledger_gone
      Sleep 500
      Goto ledger_again
    ledger_gone:
    ClearErrors
  ${endIf}
!macroend
