# llama.cpp Windows installer

llama.cpp の Windows x64 CPU・CUDA 12.4・Vulkan・ROCm 10.0 版をソースからビルドし、HSIS v0.11.2 で別々のインストーラーを作成します。モデルは同梱しません。

## 実行と公開

このリポジトリを GitHub に push し、Actions の **Build llama.cpp installer → Run workflow** を実行してください。`tag` を空にすると upstream の最新の正式リリースを使い、`v1.1.0` や `b1234` のようなタグを指定するとそのリリースを使います。完了後、Actions の成果物と Releases にセットアップ EXE と SHA-256 を公開します。既に同じタグの Release がある場合は再公開しません。

初回の正式版の手動公開後、既定ブランチのワークフローは 6 時間ごとに本家のリリースを確認します。正式版とプレリリースの両方を対象に、初回以後の未公開分を古い順に最大 20 件ずつ処理します。各リリースは4種類がすべて成功した場合にのみ公開します。別のリリースの失敗は成功分の公開を妨げず、未公開分は次回再試行します。プレリリースはこのリポジトリでもプレリリースとして公開します。GitHub のスケジュール実行には遅延や無効化があります。Actions の設定で workflow の書き込み権限と GitHub Releases の作成が許可されている必要があります。多数のリリースがある場合、Actions の使用量に注意してください。

## インストール

Windows 11 x64 向けです。Microsoft Visual C++ 再頒布可能パッケージ（x64）が必要です。CPU 版のほか、対応する GPU とドライバーに合わせて CUDA、Vulkan、ROCm を選択できます。CUDA は対応する NVIDIA ドライバー、Vulkan は Vulkan 対応ドライバーが必要です。ROCm は対応 AMD GPU と ROCm 10.0 の実行環境が必要で、hipBLAS、rocBLAS、rocSOLVER、hipBLASLt などのライブラリとカーネルを利用できるようにしてください。ハードウェアの対応状況は [本家のビルド手順](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) を参照してください。

ユーザー単位で既定の `%LOCALAPPDATA%\Programs\llama.cpp-<種類>\app` に配置し、Windows のアプリ一覧から削除できます。種類ごとに別のフォルダーにインストールされます。コマンドはそのフォルダーから実行してください。PATH は変更しません。モデルなどのユーザーデータは `app` フォルダーの外に保存してください。アンインストール時に `app` 内は削除されます。

### ROCm 実行環境の準備例

ROCm のライブラリが未導入の場合、Python が使える Windows x64 環境では、[本家のビルド手順](https://github.com/ggml-org/llama.cpp/blob/v1.1.0/.github/actions/windows-setup-rocm/action.yml)と同じ ROCm 10.0 のパッケージをユーザー専用の仮想環境に用意できます。ダウンロードと展開には空き容量が必要です。

```powershell
$rocmVenv = Join-Path $env:LOCALAPPDATA 'llama.cpp-rocm-runtime'
python -m venv $rocmVenv
& "$rocmVenv\Scripts\python.exe" -m pip install --index-url https://stable.repo.amd.com/rocm/whl-next/ 'rocm[libraries,devel]==10.0.0'
& "$rocmVenv\Scripts\rocm-sdk.exe" init
$rocmBin = (& "$rocmVenv\Scripts\rocm-sdk.exe" path --bin).Trim()
$env:PATH = "$rocmBin;$env:PATH"
& "$env:LOCALAPPDATA\Programs\llama.cpp-rocm\app\llama-cli.exe" --list-devices
```

`PATH` の変更は実行した PowerShell セッション内だけで有効です。別のセッションでは、最初の `$rocmVenv` の設定行と最後の3行を実行してください。インストール先を変更した場合は `llama-cli.exe` のパスも変更してください。仮想環境はアプリ本体とは別のフォルダーに保存されます。
