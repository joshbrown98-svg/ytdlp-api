from flask import Flask, request, jsonify
from flask_cors import CORS
from concurrent.futures import ThreadPoolExecutor
import yt_dlp

app = Flask(__name__)
CORS(app)


def extract_metadata(url):
    """Extract engagement metadata for a single URL."""
    try:
        ydl_opts = {
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
            "skip_download": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)
            return {
                "url": url,
                "views": info.get("view_count") or 0,
                "likes": info.get("like_count") or 0,
                "comments": info.get("comment_count") or 0,
            }
    except Exception:
        return {"url": url, "views": 0, "likes": 0, "comments": 0}


@app.route("/metadata", methods=["POST"])
def metadata():
    data = request.get_json()
    urls = data.get("urls", [])

    if not urls:
        return jsonify({"error": "urls array required"}), 400

    # Cap at 20 URLs
    urls = urls[:20]

    results = []
    with ThreadPoolExecutor(max_workers=min(len(urls), 8)) as executor:
        futures = {executor.submit(extract_metadata, url): url for url in urls}
        for future in futures:
            try:
                result = future.result(timeout=10)
                results.append(result)
            except Exception:
                results.append({"url": futures[future], "views": 0, "likes": 0, "comments": 0})

    # Re-order to match input URL order
    result_map = {r["url"]: r for r in results}
    ordered = [result_map.get(url, {"url": url, "views": 0, "likes": 0, "comments": 0}) for url in urls]

    return jsonify(ordered)


@app.route("/extract", methods=["POST"])
def extract():
    data = request.get_json()
    url = data.get("url")
    quality = data.get("quality", "1080")

    if not url:
        return jsonify({"error": "URL required"}), 400

    try:
        ydl_opts = {
            "format": f"best[height<={quality}][ext=mp4]/best[height<={quality}]/best[ext=mp4]/best",
            "quiet": True,
            "no_warnings": True,
            "noplaylist": True,
        }
        with yt_dlp.YoutubeDL(ydl_opts) as ydl:
            info = ydl.extract_info(url, download=False)

            video_url = info.get("url")
            if not video_url:
                formats = info.get("formats", [])
                if formats:
                    mp4s = [f for f in formats if f.get("ext") == "mp4" and (f.get("height") or 0) <= int(quality)]
                    if mp4s:
                        video_url = mp4s[-1].get("url")
                    else:
                        video_url = formats[-1].get("url")

            if not video_url:
                return jsonify({"error": "Could not extract video URL"}), 404

            title = info.get("title", "video")
            safe_title = "".join(c if c.isalnum() or c in " -_" else "" for c in title)[:80].strip()

            return jsonify({
                "url": video_url,
                "title": safe_title or "video",
                "ext": info.get("ext", "mp4"),
                "height": info.get("height"),
                "filesize": info.get("filesize") or info.get("filesize_approx"),
            })
    except yt_dlp.utils.DownloadError as e:
        return jsonify({"error": str(e)}), 422
    except Exception as e:
        return jsonify({"error": str(e)}), 500


@app.route("/health", methods=["GET"])
def health():
    return jsonify({"status": "ok"})


if __name__ == "__main__":
    app.run(host="0.0.0.0", port=8080)
