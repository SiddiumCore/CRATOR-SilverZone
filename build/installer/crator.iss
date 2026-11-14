; These identities are permanent. TEST cannot share production's installation or uninstall record.
#define ProductionAppId "{BE8FCB47-765B-460C-8D4E-F44D8B2ED02E}"
#define TestAppId "{F2BE751D-E90F-4E06-8F9B-9B031630D19B}"
#ifndef GeneratedDefines
  #error Build with build_installer.ps1; package identity and path limits are required.
#endif
#include GeneratedDefines
#if VER < EncodeVer(7, 1, 0)
  #error Inno Setup 7.1.0 or newer is required.
#endif

[Setup]
AppId={{#AppId}
AppName={#InstallName}
AppVersion={#AppVersion}
AppPublisher={#Publisher}
VersionInfoVersion={#AppVersion}.0
SetupArchitecture=x64
MinVersion=10.0
PrivilegesRequired=lowest
PrivilegesRequiredOverridesAllowed=dialog commandline
DefaultDirName={autopf}\{#InstallName}
DefaultGroupName={#InstallName}
DisableProgramGroupPage=yes
DisableWelcomePage=no
DisableDirPage=no
DisableReadyPage=no
UninstallDisplayIcon={app}\CRATOR.exe
OutputDir={#OutputDir}
OutputBaseFilename={#OutputName}
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=no
RestartApplications=no
AlwaysRestart=no
WizardStyle=modern
; Phase 9: add an owner-operated Authenticode tool, signing before payload inventory generation.
; SignTool=CRATORSign $f
; Keep Inno Setup copyright notices and web addresses, including its About box.

[Tasks]
Name: "desktopicon"; Description: "Create a desktop shortcut"; Flags: unchecked

[Files]
Source: "{#PackageDir}\CRATOR.exe"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PackageDir}\update-manifest.json"; DestDir: "{app}"; Flags: ignoreversion
Source: "{#PackageDir}\{#PayloadRoot}\*"; DestDir: "{app}\{#PayloadRoot}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{group}\{#InstallName}"; Filename: "{app}\CRATOR.exe"; WorkingDir: "{app}"
Name: "{autodesktop}\{#InstallName}"; Filename: "{app}\CRATOR.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Registry]
#if TestBuild
; TEST builds never change the owner's real lab policy.
Root: HKLM64; Subkey: "Software\CRATOR TEST"; ValueType: dword; ValueName: "DisableUpdates"; ValueData: "1"; Check: IsAdminInstallMode; Flags: uninsdeletevalue uninsdeletekeyifempty
#else
Root: HKLM64; Subkey: "Software\CRATOR"; ValueType: dword; ValueName: "DisableUpdates"; ValueData: "1"; Check: IsAdminInstallMode; Flags: uninsdeletevalue uninsdeletekeyifempty
#endif

[UninstallDelete]
Type: filesandordirs; Name: "{app}"
; Results' index files (ADR-056 stage 2) are derived from the batches and hold students' values: always removed, not only
; when the user also deletes the settings. The agent keeps them under %LOCALAPPDATA%\CRATOR whichever build it is
; (library.local_data_dir), so the folder is named, not {#InstallName}. An update never runs this section.
Type: filesandordirs; Name: "{localappdata}\CRATOR\results-index"

[Code]
const
  InvalidHandle = -1;
  PathMessage = 'CRATOR is installed in a folder with a very long path, so Windows cannot open all of its files. ' +
    'Please reinstall CRATOR and keep the folder the installer suggests.';
  RunningMessage = 'CRATOR is open. Please close CRATOR, then try again.';
  JournalMessage = 'An update is still finishing. Start CRATOR once, then run the installer again.';
  MetadataMessage = 'The installed version could not be checked. Please start CRATOR once, then try again.';

var
  UpdateLock: THandle;
  OldActive: String;
  DeleteUserData: Boolean;

function CreateFileW(Name: String; Access, Share: Cardinal; Security: NativeUInt;
  Creation, Attributes: Cardinal; Template: NativeUInt): THandle;
  external 'CreateFileW@kernel32.dll stdcall';
function CloseHandle(Handle: THandle): Boolean;
  external 'CloseHandle@kernel32.dll stdcall';
function MoveFileExW(Existing, Destination: String; Flags: Cardinal): Boolean;
  external 'MoveFileExW@kernel32.dll stdcall';
function FlushFileBuffers(Handle: THandle): Boolean;
  external 'FlushFileBuffers@kernel32.dll stdcall';
function GetFileAttributesW(Name: String): Cardinal;
  external 'GetFileAttributesW@kernel32.dll stdcall';
function GetLongPathNameW(Name, Buffer: String; Size: Cardinal): Cardinal;
  external 'GetLongPathNameW@kernel32.dll stdcall';
function EnumProcesses(var FirstPid: Integer; Size: Cardinal; var Needed: Cardinal): Boolean;
  external 'EnumProcesses@psapi.dll stdcall';
function OpenProcess(Access: Cardinal; Inherit: Boolean; Pid: Cardinal): THandle;
  external 'OpenProcess@kernel32.dll stdcall';
function QueryFullProcessImageNameW(Handle: THandle; Flags: Cardinal; Name: String; var Size: Cardinal): Boolean;
  external 'QueryFullProcessImageNameW@kernel32.dll stdcall';

procedure ReleaseLock;
begin
  if UpdateLock <> 0 then begin
    CloseHandle(UpdateLock);
    UpdateLock := 0;
  end;
end;

function PathError: String;
begin
  Result := '';
  if Length(ExpandConstant('{app}')) > {#MaxInstallRoot} then
    Result := PathMessage + #13#10#13#10 + 'Suggested folder: ' + ExpandConstant('{autopf}\{#InstallName}');
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Message: String;
begin
  Result := True;
  if (CurPageID = wpSelectDir) and not WizardSilent then begin
    Message := PathError;
    if Message <> '' then begin
      MsgBox(Message, mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function SafeTree(Path: String): Boolean;
var
  Entry: TFindRec;
begin
  Result := False;
  if (GetFileAttributesW(Path) and $400) <> 0 then exit;
  Result := True;
  if FindFirst(AddBackslash(Path) + '*', Entry) then begin
    try
      repeat
        if (Entry.Name <> '.') and (Entry.Name <> '..') then begin
          if (Entry.Attributes and $400) <> 0 then Result := False
          else if (Entry.Attributes and FILE_ATTRIBUTE_DIRECTORY) <> 0 then
            Result := SafeTree(AddBackslash(Path) + Entry.Name);
          if not Result then break;
        end;
      until not FindNext(Entry);
    finally
      FindClose(Entry);
    end;
  end;
end;

procedure SkipSpace(const Text: String; var Position: Integer);
begin
  while Position <= Length(Text) do begin
    if Pos(Text[Position], ' ' + #9#10#13) = 0 then break;
    Position := Position + 1;
  end;
end;

function ReadString(const Text: String; var Position: Integer; var Value: String): Boolean;
var
  Character: Char;
begin
  Result := False;
  Value := '';
  if Position > Length(Text) then exit;
  if Text[Position] <> '"' then exit;
  Position := Position + 1;
  while Position <= Length(Text) do begin
    Character := Text[Position];
    Position := Position + 1;
    if Character = '"' then begin
      Result := True;
      exit;
    end;
    if Ord(Character) < 32 then exit;
    if Character = '\' then begin
      if Position > Length(Text) then exit;
      Character := Text[Position];
      Position := Position + 1;
      if Pos(Character, '"\/') = 0 then exit;
    end;
    Value := Value + Character;
  end;
end;

function KeyIndex(Values: TStringList; Key: String): Integer;
var
  Index: Integer;
begin
  Result := -1;
  for Index := 0 to Values.Count - 1 do
    if Copy(Values[Index], 1, Length(Key) + 1) = Key + '=' then begin
      Result := Index;
      exit;
    end;
end;

function ValueOf(Values: TStringList; Key: String): String;
var
  Index: Integer;
begin
  Result := '';
  Index := KeyIndex(Values, Key);
  if Index >= 0 then Result := Copy(Values[Index], Length(Key) + 2, Length(Values[Index]));
end;

function ReadMetadata(Path: String; Values: TStringList): Boolean;
var
  Raw: AnsiString;
  Text, Key, Value: String;
  Position: Integer;
  Size: Integer;
begin
  Result := False;
  Values.Clear;
  if not FileSize(Path, Size) then exit;
  if (Size = 0) or (Size > 8192) then exit;
  if not LoadStringFromFile(Path, Raw) then exit;
  Text := UTF8Decode(Raw);
  Position := 1;
  SkipSpace(Text, Position);
  if Copy(Text, Position, 1) <> '{' then exit;
  Position := Position + 1;
  repeat
    SkipSpace(Text, Position);
    if not ReadString(Text, Position, Key) then exit;
    if (Pos('=', Key) > 0) or (KeyIndex(Values, Key) >= 0) then exit;
    SkipSpace(Text, Position);
    if Copy(Text, Position, 1) <> ':' then exit;
    Position := Position + 1;
    SkipSpace(Text, Position);
    if not ReadString(Text, Position, Value) then exit;
    Values.Add(Key + '=' + Value);
    SkipSpace(Text, Position);
    if Copy(Text, Position, 1) = '}' then break;
    if Copy(Text, Position, 1) <> ',' then exit;
    Position := Position + 1;
  until False;
  Position := Position + 1;
  SkipSpace(Text, Position);
  Result := Position > Length(Text);
end;

function ReferenceSyntax(Reference: String): Boolean;
var
  Index: Integer;
begin
  Result := False;
  if (Copy(Reference, 1, 9) <> 'versions/') or (Length(Reference) < 10) or (Length(Reference) > 89) then exit;
  if Pos(Reference[10], '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz') = 0 then exit;
  if Pos('..', Reference) > 0 then exit;
  for Index := 10 to Length(Reference) do
    if Pos(Reference[Index], '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._-') = 0 then exit;
  Result := True;
end;

function ValidReference(Reference: String): Boolean;
begin
  Result := ReferenceSyntax(Reference) and FileExists(ExpandConstant('{app}\') + Reference + '\CRATOR.exe');
end;

function ParseVersion(Text: String; var Parts: TArrayOfInteger): Boolean;
var
  Index, Position, Value, CharacterIndex: Integer;
  Part: String;
begin
  Result := False;
  SetArrayLength(Parts, 3);
  for Index := 0 to 2 do begin
    Position := Pos('.', Text);
    if Index = 2 then Position := Length(Text) + 1;
    if Position < 2 then exit;
    Part := Copy(Text, 1, Position - 1);
    Delete(Text, 1, Position);
    for CharacterIndex := 1 to Length(Part) do
      if Pos(Part[CharacterIndex], '0123456789') = 0 then exit;
    Value := StrToIntDef(Part, -1);
    if (Value < 0) or (Value > 65535) then exit;
    Parts[Index] := Value;
  end;
  Result := Text = '';
end;

function ValidBuildId(Build: String): Boolean;
var
  Index: Integer;
begin
  Result := False;
  if (Build = '') or (Length(Build) > 80) or (Pos('..', Build) > 0) then exit;
  if Pos(Build[1], '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz') = 0 then exit;
  for Index := 1 to Length(Build) do
    if Pos(Build[Index], '0123456789ABCDEFGHIJKLMNOPQRSTUVWXYZabcdefghijklmnopqrstuvwxyz._-') = 0 then exit;
  Result := True;
end;

function CheckVersion: String;
var
  Values: TStringList;
  Version: String;
  Installed, Incoming: TArrayOfInteger;
  Index: Integer;
begin
  Result := MetadataMessage;
  OldActive := '{#PayloadRoot}';
  if not FileExists(ExpandConstant('{app}\current.json')) then begin
    if FileExists(ExpandConstant('{app}\CRATOR.exe')) then exit;
    Result := '';
    exit;
  end;
  Values := TStringList.Create;
  try
    if not ReadMetadata(ExpandConstant('{app}\current.json'), Values) then exit;
    { The previous version is only a rollback target and may have been deleted to free space:
      only the active one must exist (inspection U2, 24 Oct 2026). }
    if (Values.Count <> 2) or not ValidReference(ValueOf(Values, 'active')) or
      not ReferenceSyntax(ValueOf(Values, 'previous')) then exit;
    OldActive := ValueOf(Values, 'active');
    Version := Copy(OldActive, 10, Length(OldActive));
    if Pos('-', Version) = 0 then exit;
    Version := Copy(Version, 1, Pos('-', Version) - 1);
    if not ParseVersion(Version, Installed) or not ParseVersion('{#AppVersion}', Incoming) then exit;
    Result := '';
    for Index := 0 to 2 do begin
      if Installed[Index] > Incoming[Index] then begin
        Result := 'A newer version of CRATOR is already installed. Please keep that version or install a newer release.';
        exit;
      end;
      if Installed[Index] < Incoming[Index] then exit;
    end;
  finally
    Values.Free;
  end;
end;

function CheckJournal: String;
var
  Values: TStringList;
  Parts: TArrayOfInteger;
  Nonce: String;
  Index: Integer;
begin
  Result := '';
  if DirExists(ExpandConstant('{app}\update-state.json')) then begin
    Result := JournalMessage;
    exit;
  end;
  if not FileExists(ExpandConstant('{app}\update-state.json')) then exit;
  Result := JournalMessage;
  Values := TStringList.Create;
  try
    if not ReadMetadata(ExpandConstant('{app}\update-state.json'), Values) then exit;
    if Values.Count <> 7 then exit;
    if not ReferenceSyntax(ValueOf(Values, 'oldActive')) or not ReferenceSyntax(ValueOf(Values, 'oldPrevious')) or
      not ReferenceSyntax(ValueOf(Values, 'newActive')) then exit;
    if not ParseVersion(ValueOf(Values, 'version'), Parts) or not ValidBuildId(ValueOf(Values, 'build')) then exit;
    Nonce := ValueOf(Values, 'nonce');
    if Length(Nonce) <> 32 then exit;
    for Index := 1 to Length(Nonce) do
      if Pos(Nonce[Index], '0123456789abcdef') = 0 then exit;
    if (ValueOf(Values, 'phase') = 'committed') or (ValueOf(Values, 'phase') = 'rolled_back') then Result := '';
  finally
    Values.Free;
  end;
end;

function NormalizedPath(Path: String): String;
var
  Buffer: String;
  Size: Cardinal;
begin
  if Copy(Path, 1, 4) = '\\?\' then Delete(Path, 1, 4);
  SetLength(Buffer, 32768);
  Size := GetLongPathNameW(Path, Buffer, 32768);
  if (Size > 0) and (Size < 32768) then Path := Copy(Buffer, 1, Size);
  Result := Lowercase(ExpandFileName(Path));
end;

function CheckRunning: String;
var
  Pids: TArrayOfInteger;
  Needed, Size: Cardinal;
  Index: Integer;
  Handle: THandle;
  Image, Root, Name: String;
begin
  Result := 'CRATOR could not be checked. Please restart this PC, then try again.';
  SetArrayLength(Pids, 8192);
  if not EnumProcesses(Pids[0], 8192 * 4, Needed) then exit;
  if Needed >= 8192 * 4 then exit;
  Result := '';
  Root := AddBackslash(NormalizedPath(ExpandConstant('{app}')));
  for Index := 0 to (Needed div 4) - 1 do begin
    Handle := OpenProcess($1000, False, Pids[Index]);
    if Handle <> 0 then begin
      try
        Size := 32768;
        SetLength(Image, Size);
        if QueryFullProcessImageNameW(Handle, 0, Image, Size) then begin
          SetLength(Image, Size);
          Image := NormalizedPath(Image);
          Name := ExtractFileName(Image);
          if ((Name = 'crator.exe') or (Name = 'cratorrunner.exe')) and
            (Copy(Image, 1, Length(Root)) = Root) then begin
            Result := RunningMessage;
            exit;
          end;
        end;
      finally
        CloseHandle(Handle);
      end;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Identity: AnsiString;
  Root, Parent: String;
  Entry: TFindRec;
begin
  ReleaseLock;
  Result := PathError;
  if Result <> '' then begin
    Log('CRATOR installer refused: ' + Result);
    exit;
  end;
  Root := ExpandConstant('{app}');
  Parent := Root;
  while Length(Parent) > 3 do begin
    if DirExists(Parent) then
      if (GetFileAttributesW(Parent) and $400) <> 0 then begin
        Result := 'Please choose an ordinary folder for CRATOR.';
        break;
      end;
    Parent := ExtractFileDir(Parent);
  end;
  if (Result = '') and DirExists(Root) then begin
    if not SafeTree(Root) then Result := 'Please choose an ordinary folder for CRATOR.';
    if FileExists(Root + '\installer-id.txt') then begin
      if not LoadStringFromFile(Root + '\installer-id.txt', Identity) then Result := MetadataMessage
      else if String(Identity) <> '{#AppId}' then Result := 'This folder belongs to another CRATOR installation. Choose another folder.';
    end else if FindFirst(Root + '\*', Entry) then begin
      try
        repeat
          if (Entry.Name <> '.') and (Entry.Name <> '..') then begin
            Result := 'Please choose an empty folder for CRATOR.';
            break;
          end;
        until not FindNext(Entry);
      finally
        FindClose(Entry);
      end;
    end;
  end;
  if Result = '' then Result := CheckRunning;
  if Result = '' then begin
    if not ForceDirectories(Root) then Result := 'CRATOR could not use this folder. Please choose another folder.'
    else begin
      UpdateLock := CreateFileW(Root + '\update.lock', $C0000000, 0, 0, 4, $80, 0);
      if UpdateLock = THandle(InvalidHandle) then begin
        UpdateLock := 0;
        Result := 'Another update is running. Please wait for it to finish, then try again.';
      end;
    end;
  end;
  if Result = '' then Result := CheckJournal;
  if Result = '' then Result := CheckVersion;
  if Result = '' then Result := CheckRunning;
  if Result <> '' then begin
    Log('CRATOR installer refused: ' + Result);
    ReleaseLock;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Temporary, Pointer: String;
  Handle: THandle;
begin
  if CurStep = ssPostInstall then begin
    Temporary := ExpandConstant('{app}\.current-installer.tmp');
    Pointer := '{' + #10 + '  "active": "{#PayloadRoot}",' + #10 +
      '  "previous": "' + OldActive + '"' + #10 + '}' + #10;
    if not SaveStringToFile(Temporary, AnsiString(Pointer), False) then RaiseException('CRATOR could not save its version.');
    Handle := CreateFileW(Temporary, $C0000000, 0, 0, 3, $80, 0);
    if Handle = THandle(InvalidHandle) then RaiseException('CRATOR could not save its version.');
    try
      if not FlushFileBuffers(Handle) then RaiseException('CRATOR could not save its version.');
    finally
      CloseHandle(Handle);
    end;
    if not MoveFileExW(Temporary, ExpandConstant('{app}\current.json'), $1 or $8) then
      RaiseException('CRATOR could not switch versions. Please run the installer again.');
    if not SaveStringToFile(ExpandConstant('{app}\installer-id.txt'), '{#AppId}', False) then
      RaiseException('CRATOR could not save its installation details.');
    Log('CRATOR pointer committed: ' + Pointer);
    ReleaseLock;
  end;
end;

procedure DeinitializeSetup;
begin
  ReleaseLock;
end;

procedure InitializeWizard;
begin
#if TestBuild
  WizardForm.WelcomeLabel2.Caption := 'TEST BUILD – NEVER PUBLISH' + #13#10#13#10 +
    'This copy is only for release checks. It uses its own folder and shortcuts.';
#endif
end;

function UpdateReadyMemo(Space, NewLine, MemoUserInfoInfo, MemoDirInfo, MemoTypeInfo,
  MemoComponentsInfo, MemoGroupInfo, MemoTasksInfo: String): String;
begin
  Result := 'Install {#InstallName} {#AppVersion} in:' + NewLine + ExpandConstant('{app}') + NewLine + NewLine +
    'Your templates and settings will be kept. You accept the Terms when you activate CRATOR.';
  if IsAdminInstallMode then Result := Result + NewLine + 'For this PC: updates are installed by your IT team.';
end;

function InitializeUninstall: Boolean;
var
  Message: String;
begin
  Message := CheckRunning;
  Result := Message = '';
  if not Result then begin
    Log('CRATOR uninstall refused: ' + Message);
    if not UninstallSilent then MsgBox(Message, mbError, MB_OK);
  end;
  DeleteUserData := False;
  if Result and not UninstallSilent then
    DeleteUserData := MsgBox('Also delete your CRATOR templates, settings and licence files? ' +
      'Only your own Windows account is affected.', mbConfirmation, MB_YESNO or MB_DEFBUTTON2) = IDYES;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if (CurUninstallStep = usPostUninstall) and DeleteUserData then begin
    DelTree(ExpandConstant('{userappdata}\{#InstallName}'), True, True, True);
    DelTree(ExpandConstant('{localappdata}\{#InstallName}'), True, True, True);
  end;
end;
