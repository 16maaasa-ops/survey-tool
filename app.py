import sys
import locale

try:
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    sys.stderr.reconfigure(encoding="utf-8", errors="replace")
except AttributeError:
    pass

locale.getpreferredencoding = lambda do_setlocale=True: "UTF-8"

import streamlit as st
import pandas as pd
import os
from dotenv import load_dotenv

load_dotenv()


def get_secret(key):
    try:
        return st.secrets[key]
    except Exception:
        return os.environ.get(key, "")


def analyze_responses(responses, question_name):
    import httpx
    import json as json_lib

    api_key = get_secret("ANTHROPIC_API_KEY")
    if not api_key:
        raise ValueError("APIキーが設定されていません。")

    valid_responses = [r for r in responses if r.strip() and r != "nan"]
    responses_text = "\n".join([f"- {r}" for r in valid_responses])

    prompt = (
        f"以下は「{question_name}」というアンケート質問への回答一覧です。\n"
        f"回答数：{len(valid_responses)}件\n\n"
        f"{responses_text}\n\n"
        "この回答を分析して、以下の形式で日本語でまとめてください：\n\n"
        "## 良かった点\n"
        "（ポジティブな回答を箇条書きで。似た意見はまとめて件数も記載）\n\n"
        "## 改善点・要望\n"
        "（ネガティブな回答・改善要望を箇条書きで。似た意見はまとめて件数も記載）\n\n"
        "## 全体の傾向\n"
        "（全体的な印象を2〜3文でまとめる）"
    )

    body = json_lib.dumps(
        {
            "model": "claude-sonnet-4-6",
            "max_tokens": 2000,
            "messages": [{"role": "user", "content": prompt}],
        },
        ensure_ascii=False,
    ).encode("utf-8")

    with httpx.Client() as http:
        response = http.post(
            "https://api.anthropic.com/v1/messages",
            content=body,
            headers={
                "x-api-key": api_key,
                "anthropic-version": "2023-06-01",
                "content-type": "application/json; charset=utf-8",
            },
            timeout=60,
        )
        response.raise_for_status()
        return response.json()["content"][0]["text"]


def load_csv(uploaded_file):
    try:
        return pd.read_csv(uploaded_file, encoding="utf-8-sig")
    except UnicodeDecodeError:
        uploaded_file.seek(0)
        return pd.read_csv(uploaded_file, encoding="shift_jis")


def main():
    st.set_page_config(page_title="アンケートまとめツール", page_icon="📊", layout="centered")
    st.title("📊 アンケート結果まとめツール")
    st.write("CSVをアップロードするだけで、アンケートの自由記述をAIが自動で整理します！")

    st.divider()

    uploaded_file = st.file_uploader(
        "CSVファイルをアップロードしてください",
        type=["csv"],
        help="Googleフォーム → スプレッドシート → ファイル → CSVでダウンロードしたファイルを使用してください",
    )

    if uploaded_file:
        try:
            df = load_csv(uploaded_file)
            st.success(f"✅ {len(df)}件の回答を読み込みました")

            with st.expander("データのプレビュー（最初の3行）"):
                st.dataframe(df.head(3))

            st.divider()
            st.subheader("分析する質問を選んでください")
            st.caption("自由記述の回答が入っている列にチェックを入れてください")

            selected_columns = []
            for col in df.columns.tolist():
                if st.checkbox(col, key=f"col_{col}"):
                    selected_columns.append(col)

            if selected_columns:
                st.divider()
                if st.button("まとめる", type="primary", use_container_width=True):
                    st.session_state.results = {}

                    for col in selected_columns:
                        responses = df[col].dropna().astype(str).tolist()
                        valid = [r for r in responses if r.strip() and r != "nan"]

                        if not valid:
                            st.warning(f"「{col}」に有効な回答がありませんでした。")
                            continue

                        with st.spinner(f"「{col}」を分析しています... ({len(valid)}件)"):
                            try:
                                result = analyze_responses(valid, col)
                                st.session_state.results[col] = result
                            except ValueError as e:
                                st.error(str(e))
                            except Exception as e:
                                st.error(f"分析中にエラーが発生しました。しばらくしてから再度お試しください。\n\n詳細：{str(e)}")

        except Exception as e:
            st.error(f"ファイルの読み込みに失敗しました。CSVファイルか確認してください。\n\n詳細：{str(e)}")

    if "results" in st.session_state and st.session_state.results:
        st.divider()
        st.success("分析完了！")

        all_text = ""
        for col, result in st.session_state.results.items():
            st.subheader(f"📝 {col}")
            st.markdown(result)
            all_text += f"【{col}】\n{result}\n\n"
            st.divider()

        st.subheader("📋 結果をコピーする")
        st.caption("テキストをクリック → 全選択（Ctrl+A）→ コピー（Ctrl+C）でコピーできます")
        st.text_area(
            label="コピー用テキスト",
            value=all_text,
            height=200,
            label_visibility="collapsed",
        )


if __name__ == "__main__":
    main()
