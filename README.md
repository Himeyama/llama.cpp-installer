# llama.cpp Windows installer

llama.cpp の Windows x64 CPU 版をソースからビルドし、HSIS v0.11.2 でインストーラーを作成します。GPU バックエンドやモデルは同梱しません。

## 実行と公開

このリポジトリを GitHub に push し、Actions の **Build llama.cpp installer → Run workflow** を実行してください。`tag` を空にすると upstream の最新の正式リリースを使い、`v1.1.0` や `b1234` のようなタグを指定するとそのリリースを使います。完了後、Actions の成果物と Releases にセットアップ EXE と SHA-256 を公開します。既に同じタグの Release がある場合は再公開しません。

初回の正式版の手動公開後、既定ブランチのワークフローは 6 時間ごとに正式リリースを確認し、初回以後の未公開リリースをまとめて処理します。定期実行は `v1.1.0` のような正式版タグが対象で、プレリリースは手動で指定できます。GitHub のスケジュール実行には遅延や無効化があります。Actions の設定で workflow の書き込み権限と GitHub Releases の作成が許可されている必要があります。

## インストール

Windows 11 x64 向けです。ユーザー単位で既定の `%LOCALAPPDATA%\Programs\llama.cpp\app` に配置し、Windows のアプリ一覧から削除できます。コマンドはそのフォルダーから実行してください。PATH は変更しません。モデルなどのユーザーデータは `app` フォルダーの外に保存してください。アンインストール時に `app` 内は削除されます。
