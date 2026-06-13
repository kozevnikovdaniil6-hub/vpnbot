import os
import requests
import re
import yaml
from flask import Flask, request, jsonify
import telegram

BOT_TOKEN = os.environ.get("BOT_TOKEN")  # токен в настройках Railway
if not BOT_TOKEN:
    raise ValueError("No BOT_TOKEN set")

bot = telegram.Bot(token=BOT_TOKEN)
app = Flask(__name__)

SOURCES = [
    "https://raw.githubusercontent.com/coldwater-10/V2Hub2/main/merged",
    "https://raw.githubusercontent.com/Epodonios/v2ray-configs/main/All_Configs_Sub.txt",
    "https://raw.githubusercontent.com/ninjastrikers/Nexus-nodes/main/configs/all.txt"
]

def fetch_configs():
    links = set()
    for url in SOURCES:
        try:
            r = requests.get(url, timeout=20)
            if r.status_code == 200:
                found = re.findall(r'(?:vmess|vless|trojan|ss)://[A-Za-z0-9+/=_-]+', r.text)
                links.update(found)
        except:
            pass
    return list(links)

def build_clash_yaml(links):
    proxies = []
    for idx, link in enumerate(links[:200]):  # не больше 200, чтобы не перегружать
        proxy = None
        if link.startswith("vmess://"):
            import json, base64
            try:
                data = json.loads(base64.b64decode(link[8:]).decode())
                proxy = {
                    "name": f"vm_{idx}",
                    "type": "vmess",
                    "server": data.get("add", ""),
                    "port": int(data.get("port", 0)),
                    "uuid": data.get("id", ""),
                    "alterId": data.get("aid", 0),
                    "cipher": data.get("scy", "auto"),
                    "udp": True
                }
                if data.get("tls") == "tls":
                    proxy["tls"] = True
                    proxy["skip-cert-verify"] = True
            except:
                pass
        elif link.startswith("vless://"):
            from urllib.parse import urlparse, parse_qs
            parsed = urlparse(link)
            if parsed.hostname and parsed.port:
                q = parse_qs(parsed.query)
                proxy = {
                    "name": f"vl_{idx}",
                    "type": "vless",
                    "server": parsed.hostname,
                    "port": parsed.port,
                    "uuid": parsed.username,
                    "encryption": q.get("encryption", ["none"])[0],
                    "udp": True
                }
                if q.get("security", ["none"])[0] == "tls":
                    proxy["tls"] = True
                    proxy["skip-cert-verify"] = True
        elif link.startswith("trojan://"):
            parsed = urlparse(link)
            if parsed.hostname and parsed.port:
                proxy = {
                    "name": f"tr_{idx}",
                    "type": "trojan",
                    "server": parsed.hostname,
                    "port": parsed.port,
                    "password": parsed.username,
                    "udp": True,
                    "tls": True,
                    "skip-cert-verify": True
                }
        elif link.startswith("ss://"):
            # упрощённый парсинг
            body = link[5:].split("#")[0]
            if "@" in body:
                method_pass, server_port = body.split("@")
                if ":" in method_pass:
                    method, password = method_pass.split(":", 1)
                    server, port = server_port.split(":")
                    proxy = {
                        "name": f"ss_{idx}",
                        "type": "ss",
                        "server": server,
                        "port": int(port),
                        "cipher": method,
                        "password": password,
                        "udp": True
                    }
        if proxy and proxy.get("server") and proxy.get("port"):
            proxies.append(proxy)

    if not proxies:
        return None

    config = {
        "proxies": proxies,
        "proxy-groups": [
            {
                "name": "PROXY",
                "type": "select",
                "proxies": [p["name"] for p in proxies] + ["DIRECT"]
            }
        ],
        "rules": ["MATCH,PROXY"]
    }
    return yaml.dump(config, allow_unicode=True, sort_keys=False)

@app.route(f"/{BOT_TOKEN}", methods=["POST"])
def webhook():
    update = telegram.Update.de_json(request.get_json(force=True), bot)
    chat_id = update.effective_chat.id
    if update.message and update.message.text == "/get":
        bot.send_message(chat_id, "Собираю свежие конфиги... (до 20 сек)")
        links = fetch_configs()
        if not links:
            bot.send_message(chat_id, "Не удалось получить конфиги, попробуй позже.")
            return "ok", 200
        yaml_str = build_clash_yaml(links)
        if yaml_str:
            bot.send_document(chat_id, document=("config.yaml", yaml_str.encode()), caption=f"✅ {len(links)} ссылок, {len(yaml_str.split('proxies:'))-1} прокси в YAML")
        else:
            # fallback: отправить сырой список
            bot.send_document(chat_id, document=("subscription.txt", "\n".join(links).encode()), caption="Сырые ссылки (вставь как текст)")
    return "ok", 200

@app.route("/")
def index():
    return "VPN Bot is running"

if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port)