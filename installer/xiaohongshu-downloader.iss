#define AppName "小红书下载器"
#define AppVersion "2.9.1"
#define AppPublisher "aland685"
#define AppURL "https://github.com/aland685/xiaohongshu-downloader"
#define BuildDir "..\build\exe.win-amd64-3.13"

[Setup]
AppId={{8F3B7C2E-4D6A-4A9B-9C1E-7F2A5D8B3C41}
AppName={#AppName}
AppVersion={#AppVersion}
AppVerName={#AppName} {#AppVersion}
AppPublisher={#AppPublisher}
AppPublisherURL={#AppURL}
AppSupportURL={#AppURL}
AppUpdatesURL={#AppURL}/releases
DefaultDirName={localappdata}\Programs\{#AppName}
DefaultGroupName={#AppName}
DisableProgramGroupPage=yes
DisableDirPage=no
UsePreviousAppDir=yes
DirExistsWarning=yes
PrivilegesRequired=lowest
OutputDir=..\dist
OutputBaseFilename=小红书下载器_Setup_{#AppVersion}
SetupIconFile=..\static\XHS-Downloader.ico
UninstallDisplayIcon={app}\小红书下载器-GUI.exe
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
CloseApplications=yes
RestartApplications=no
LicenseFile=..\LICENSE
VersionInfoVersion=2.9.1.0

[Languages]
Name: "chinesesimplified"; MessagesFile: "Languages\ChineseSimplified.isl"
Name: "english"; MessagesFile: "compiler:Default.isl"

[Tasks]
Name: "desktopicon"; Description: "创建桌面快捷方式"; GroupDescription: "附加任务："; Flags: checkedonce

[Files]
Source: "{#BuildDir}\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs; Excludes: "Volume\*,portable.flag"

[Icons]
Name: "{group}\{#AppName}"; Filename: "{app}\小红书下载器-GUI.exe"
Name: "{group}\小红书下载视频"; Filename: "{code:GetDownloadRoot}"
Name: "{autodesktop}\{#AppName}"; Filename: "{app}\小红书下载器-GUI.exe"; Tasks: desktopicon
Name: "{autodesktop}\小红书下载视频"; Filename: "{code:GetDownloadRoot}"; Tasks: desktopicon

[Registry]
Root: HKCU; Subkey: "Software\小红书下载器"; ValueType: string; ValueName: "DownloadRoot"; ValueData: "{code:GetDownloadRoot}"; Flags: uninsdeletekey

[Run]
Filename: "{app}\小红书下载器-GUI.exe"; Description: "启动{#AppName}"; Flags: nowait postinstall skipifsilent

[UninstallDelete]
Type: filesandordirs; Name: "{localappdata}\小红书下载器"
Type: filesandordirs; Name: "{app}"

[Code]
var
  DownloadPage: TInputDirWizardPage;
  DownloadRoot: String;

function GetDriveTypeW(lpRootPathName: String): Cardinal;
  external 'GetDriveTypeW@kernel32.dll stdcall';

function IsFixedDrive(const Drive: String): Boolean;
begin
  Result := GetDriveTypeW(Drive) = 3;
end;

function NormalizeDir(Value: String): String;
begin
  Result := Trim(Value);
  while (Length(Result) > 3) and (Result[Length(Result)] = '\') do
    Delete(Result, Length(Result), 1);
end;

function IsDriveRoot(const Value: String): Boolean;
begin
  Result := (Length(NormalizeDir(Value)) <= 3)
    and (Length(NormalizeDir(Value)) >= 2)
    and (NormalizeDir(Value)[2] = ':');
end;

function IsWritableDir(const Value: String): Boolean;
var
  TestFile: String;
begin
  Result := False;
  if Value = '' then
    exit;
  if not ForceDirectories(Value) then
    exit;
  if not DirExists(Value) then
    exit;
  TestFile := Value + '\.write-test.tmp';
  if SaveStringToFile(TestFile, 'x', False) then
  begin
    DeleteFile(TestFile);
    Result := True;
  end;
end;

function LargestFixedDrive(): String;
var
  Index: Integer;
  Drive: String;
  FreeMB, TotalMB: Cardinal;
  BestFree: Cardinal;
  BestDrive: String;
begin
  BestFree := 0;
  BestDrive := '';
  for Index := 2 to 25 do
  begin
    Drive := Chr(Ord('A') + Index) + ':\';
    if not IsFixedDrive(Drive) then
      continue;
    if not GetSpaceOnDisk(Drive, True, FreeMB, TotalMB) then
      continue;
    if FreeMB > BestFree then
    begin
      BestFree := FreeMB;
      BestDrive := Drive;
    end;
  end;
  Result := BestDrive;
end;

function DefaultDownloadRoot(): String;
var
  Drive: String;
begin
  Drive := LargestFixedDrive();
  if Drive <> '' then
    Result := Drive + '小红书下载视频'
  else
    Result := ExpandConstant('{userprofile}\Downloads\小红书下载视频');
end;

function FallbackDownloadRoot(): String;
begin
  Result := ExpandConstant('{userprofile}\Downloads\小红书下载视频');
end;

function GetDownloadRoot(Param: String): String;
begin
  Result := DownloadRoot;
end;

procedure InitializeWizard();
begin
  DownloadRoot := DefaultDownloadRoot();
  DownloadPage := CreateInputDirPage(
    wpSelectDir,
    '选择下载目录',
    '视频、音频和图文将保存到哪里？',
    '安装器会自动选择剩余空间最大的固定磁盘；也可以点击浏览修改。',
    False,
    ''
  );
  DownloadPage.Add('下载总目录：');
  DownloadPage.Values[0] := DownloadRoot;
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  DirValue: String;
  WinDir: String;
begin
  Result := True;
  if CurPageID = wpSelectDir then
  begin
    DirValue := NormalizeDir(WizardForm.DirEdit.Text);
    WinDir := NormalizeDir(ExpandConstant('{win}'));
    if DirValue = '' then
    begin
      MsgBox('安装目录不能为空。', mbError, MB_OK);
      Result := False;
      exit;
    end;
    if IsDriveRoot(DirValue) then
    begin
      MsgBox('不能直接安装到磁盘根目录，请选择一个文件夹。', mbError, MB_OK);
      Result := False;
      exit;
    end;
    if (Length(DirValue) >= Length(WinDir))
      and (CompareText(Copy(DirValue, 1, Length(WinDir)), WinDir) = 0) then
    begin
      MsgBox('不能安装到 Windows 系统目录。', mbError, MB_OK);
      Result := False;
      exit;
    end;
    if not IsWritableDir(DirValue) then
    begin
      MsgBox('当前用户没有写入该安装目录的权限，请选择其他目录。', mbError, MB_OK);
      Result := False;
      exit;
    end;
  end;

  if CurPageID = DownloadPage.ID then
  begin
    DirValue := NormalizeDir(DownloadPage.Values[0]);
    if DirValue = '' then
      DirValue := FallbackDownloadRoot();
    if IsDriveRoot(DirValue) then
      DirValue := DirValue + '小红书下载视频';
    if not IsWritableDir(DirValue) then
    begin
      DirValue := FallbackDownloadRoot();
      if not IsWritableDir(DirValue) then
      begin
        MsgBox('下载目录不可写，且回退目录也无法创建，请手动选择一个可写目录。', mbError, MB_OK);
        Result := False;
        exit;
      end;
      DownloadPage.Values[0] := DirValue;
      MsgBox('原下载目录不可写，已自动改为：' + #13#10 + DirValue, mbInformation, MB_OK);
    end;
    DownloadRoot := DirValue;
  end;
end;

procedure CurStepChanged(CurStep: TSetupStep);
begin
  if CurStep = ssPostInstall then
  begin
    ForceDirectories(ExpandConstant('{localappdata}\小红书下载器'));
    ForceDirectories(DownloadRoot + '\视频');
    ForceDirectories(DownloadRoot + '\音频');
    ForceDirectories(DownloadRoot + '\图文');
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
var
  RootValue: String;
begin
  if CurUninstallStep = usPostUninstall then
  begin
    if RegQueryStringValue(HKCU, 'Software\小红书下载器', 'DownloadRoot', RootValue) then
    begin
      if DirExists(RootValue) then
      begin
        if MsgBox(
          '是否同时删除下载目录？' + #13#10 + RootValue + #13#10 +
          '选择“否”会保留已经下载的视频、音频和图片。',
          mbConfirmation,
          MB_YESNO
        ) = IDYES then
          DelTree(RootValue, True, True, True);
      end;
    end;
  end;
end;
