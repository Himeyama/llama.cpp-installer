# llama.cpp Windows installer

llama.cpp の Windows x64 CPU・CUDA 12.4・Vulkan・ROCm 10.0 版をソースからビルドし、HSIS v0.11.2 で別々のインストーラーを作成します。モデルは同梱しません。

## 実行と公開

このリポジトリを GitHub に push し、Actions の **Build llama.cpp installer → Run workflow** を実行してください。`tag` を空にすると upstream の最新の正式リリースを使い、`v1.1.0` のような正式版タグを指定するとそのリリースを使います。完了後、Actions の成果物と Releases にセットアップ EXE と SHA-256 を公開します。既に同じタグの Release がある場合は再公開しません。

既定ブランチのワークフローは 6 時間ごとに本家のリリースを確認します。初回は最新の正式リリースをビルドします。以降は未公開の正式版を古い順に最大 20 件ずつ処理します。各リリースは CPU・CUDA・Vulkan・ROCm の 4 版がそろい、全ファイルの SHA-256 が一致した場合に公開します。別のリリースの失敗は成功分の公開を妨げず、未公開分は次回再試行します。GitHub のスケジュール実行には遅延や無効化があります。Actions の設定で workflow の書き込み権限と GitHub Releases の作成が許可されている必要があります。多数のリリースがある場合、Actions の使用量に注意してください。

### CUDA・ROCm の並列ビルド

各タグの `ggml-cuda` と `ggml-hip` のコンパイルをソースファイル単位で4分割し、それぞれ最大4台の Windows ランナーで処理します。ROCm は各組が同じ20種類の GPU を対象にします。最後にオブジェクトの一覧を照合し、バックエンドごとにリンクします。中間成果物の保存期間は7日間です。

分割数を変更するときは、`.github/workflows/release.yml` の `cuda-objects` と `rocm-objects` の `matrix.shard` と `scripts/gpu_objects.py` の `SHARDS` を合わせてください。CMake が生成する Ninja のコンパイル規則が変わった場合は、同スクリプトの `compile_edges` と `tests/test_gpu_objects.py` を確認してください。

## インストール

Windows 11 x64 向けです。Microsoft Visual C++ 再頒布可能パッケージ（x64）が必要です。CPU 版のほか、対応する GPU とドライバーに合わせて CUDA、Vulkan、ROCm を選択できます。CUDA は対応する NVIDIA ドライバー、Vulkan は Vulkan 対応ドライバーが必要です。ROCm は対応 AMD GPU（RDNA 1〜4 シリーズ等）と対応ドライバーが必要です。ハードウェアの対応状況は [本家のビルド手順](https://github.com/ggml-org/llama.cpp/blob/master/docs/build.md) を参照してください。

ユーザー単位で既定の `%LOCALAPPDATA%\Programs\llama.cpp-<種類>\app` に配置し、Windows のアプリ一覧から削除できます。種類ごとに別のフォルダーにインストールされます。コマンドはそのフォルダーから実行してください。PATH は変更しません。モデルなどのユーザーデータは `app` フォルダーの外に保存してください。アンインストール時に `app` 内は削除されます。

ROCm 版には ROCm 10.0 のランタイム DLL と対象 GPU 向けの BLAS カーネルデータを同梱しています。実行時は `--list-devices` で GPU の認識を確認し、`-ngl 99`（または `--n-gpu-layers 99`）などのオプションでモデルの層を GPU に割り当ててください。
