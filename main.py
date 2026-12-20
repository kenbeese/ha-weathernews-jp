#! /usr/bin/env python
import os
import sys
import argparse
import pickle
import requests
import json
import time
import random
import yaml
from datetime import datetime, timedelta
from bs4 import BeautifulSoup
from logging import getLogger, basicConfig, DEBUG, WARNING, StreamHandler
from logging.handlers import RotatingFileHandler
import paho.mqtt.client as mqtt

logger = getLogger(__name__)


def parse_args():
    parser = argparse.ArgumentParser(description="Fetch and parse a webpage.")
    parser.add_argument("--debug", action="store_true", help="Run in debug mode")
    parser.add_argument(
        "--delay",
        type=int,
        default=None,
        help="Delay in seconds before fetching the page",
    )
    parser.add_argument("--logfile", type=str, default=None, help="Log file path")
    args = parser.parse_args()

    if args.logfile is not None:
        handler = RotatingFileHandler(args.logfile, maxBytes=1000000, backupCount=7)
    else:
        handler = StreamHandler(sys.stdout)
    basicConfig(
        level=DEBUG if args.debug else WARNING,
        format="[%(asctime)s] %(levelname)s:%(filename)s:%(funcName)s: %(message)s",
        handlers=[handler],
    )
    return args


code2condition = {
    "100": "sunny",
    "101": "partlycloudy",
    "102": "rainy",
    "103": "rainy",
    "104": "snowy",
    "105": "snowy",
    "106": "rainy",
    "107": "rainy",
    "108": "rainy",
    "111": "partlycloudy",
    "114": "rainy",
    "115": "snowy",
    "116": "snowy",
    "117": "snowy",
    "118": "rainy",
    "119": "rainy",
    "120": "rainy",
    "121": "rainy",
    "122": "rainy",
    "123": "sunny",
    "124": "sunny",    
    "125": "rainy",
    "126": "rainy",
    "127": "rainy",
    "128": "rainy",
    "129": "rainy",
    "130": "sunny",
    "131": "sunny",
    "132": "partlycloudy",    
    "200": "cloudy",
    "201": "partlycloudy",
    "202": "rainy",
    "203": "rainy",
    "204": "snowy",
    "205": "snowy",
    "206": "rainy",
    "207": "rainy",
    "210": "partlycloudy",
    "211": "partlycloudy",
    "212": "rainy",
    "213": "rainy",
    "214": "rainy",
    "215": "snowy",
    "216": "snowy",
    "217": "snowy",
    "218": "rainy",
    "219": "rainy",    
    "260": "snowy",
    "300": "rainy", 
    "301": "rainy",
    "302": "rainy",
    "303": "snowy-rainy",
    "304": "rainy",
    "311": "rainy",
    "313": "rainy",
    "314": "snowy-rainy",
    "315": "snowy-rainy",    
    "316": "rainy",
    "317": "rainy",
    "400": "snowy",
    "402": "snowy",
    "403": "snowy-rainy",
    "411": "snowy",
    "413": "snowy",
    "414": "snowy-rainy",    
    "430": "snowy",
    "500": "sunny",
    "550": "sunny",
    "552": "partlycloudy",
    "553": "rainy",
    "562": "partlycloudy",
    "572": "partlycloudy",
    "582": "partlycloudy",
    "600": "sunny",
    "650": "rainy",
    "850": "pouring", # heavy rain
    "851": "pouring",
    "852": "pouring",
    "861": "pouring",
    "862": "pouring",
    "871": "pouring",
    "872": "pouring",
    "873": "pouring",
    "881": "pouring",
    "882": "pouring",
    "883": "pouring",
    "950": "snowy", # heavy snow
}
# fog
# hail : hyou
# lightning
# lightning-rainy
# snowy-rainy
# windy
# windy-variant  : winds and clouds


def load_config(path=os.path.join(os.path.dirname(__file__),"config.yml")):
    if not os.path.exists(path):
        raise FileNotFoundError(f"Config file not found: {path}")
    with open(path, "r") as f:
        config = yaml.safe_load(f)
    return config


def main():
    args = parse_args()
    config = load_config()
    if args.debug:
        logger.info("Debug mode is enabled. Using cached soup data.")
        with open("soup.pkl", "rb") as f:
            soup = pickle.load(f)

    else:
        if args.delay is not None:
            time.sleep(args.delay)
        else:
            rand_num = random.randint(0, 600)
            time.sleep(rand_num)
        url = config["scraping"]["weathernews_url"]
        logger.info("Starting the weather data fetcher...")
        soup = get_soup(url)
        # for hourly

        # soup_hourly = get_soup(url)
        with open("soup.pkl", "wb") as f:
            pickle.dump(soup, f)
    logger.info("Weather data fetcher completed successfully.")

    logger.info("parsing weather data...")
    current_weather = get_current_weather(soup)
    daily_forecast = get_daily_forecast(soup)
    hourly_forecast = get_hourly_forecast(soup)
    update_today_temperatures(
        daily_forecast, hourly_forecast, current_weather["temperature"]
    )
    logger.info("Weather data parsed successfully.")

    username = config["mqtt"]["username"]
    password = config["mqtt"]["password"]
    server_ip = config["mqtt"]["broker"]
    port = config["mqtt"]["port"]
    topic_root = config["mqtt"]["topic"]
    client = connect_mqtt(server_ip, port, username, password)
    logger.info("publishing weather data to MQTT broker...")
    publish(client, os.path.join(topic_root, "current"), current_weather)
    publish(client, os.path.join(topic_root, "hourly"), hourly_forecast)
    publish(client, os.path.join(topic_root, "daily"), daily_forecast)
    logger.info("Weather data published successfully.")
    client.disconnect()


def get_current_weather(soup):
    box = soup.select("section.observedValue > div.box")
    assert len(box) == 1, "Expected exactly one box for current weather"
    box = box[0]
    cond_code = box.find("img")["src"] = (
        box.find("img")["src"].split("/")[-1].split(".")[0]
    )
    out = {}
    cond = convert_code2condition(cond_code)
    out["condition"] = cond
    for key, p in zip(
        ["temperature", "humidity", "pressure", "wind"],
        box.select("li.obs_block > div.obs_content > div.inner > p.value"),
    ):
        out[key] = p.text.strip()
    out["last_update"] = datetime.now().strftime("%Y-%m-%d %H:%M:%S")
    return out


def get_daily_forecast(soup):
    day_list = soup.find("div", id="flick_list_week").find_all(
        "ul", class_="wxweek_content"
    )
    datetimes, conditions, temp_highs, temp_lows, rains = [], [], [], [], []
    day_list = [day_info for day_info in day_list if "past" not in day_info["class"]]
    for i, day_info in enumerate(day_list):
        day = day_info.find("p", class_="day").text.strip()
        condcode = (
            day_info.find("img", class_="wx__icon")["src"].split("/")[-1].split(".")[0]
        )
        cond = convert_code2condition(condcode)
        rain = day_info.find("li", class_="rain").text.strip().split("%")[0]
        temp_high = day_info.find("li", class_="high").text.strip().split("℃")[0]
        temp_low = day_info.find("li", class_="low").text.strip().split("℃")[0]
        today = datetime.now().day
        dt = datetime.now().replace(
            hour=0, minute=0, second=0, microsecond=0
        ) + timedelta(days=i)
        datetimes.append(dt.strftime("%Y-%m-%d %H:%M:%S"))
        conditions.append(cond)
        rains.append(rain)
        temp_highs.append(temp_high)
        temp_lows.append(temp_low)
    out = {
        "last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "datetime": datetimes,
        "condition": conditions,
        "rain": rains,
        "temperature_high": temp_highs,
        "temperature_low": temp_lows,
    }
    return out


def get_hourly_forecast(soup):
    groups = soup.find("div", id="flick_list_1hour").find_all(class_="group")

    prev_day = None
    for i, g in enumerate(groups):
        c = g.find("ul", id="wx__1hour0")
        if c:
            prev_day = i

    if prev_day is None:
        logger.error("Could not find the current hour group.")
        logger.error(str(groups))
        raise ValueError("Could not find the current hour group.")

    all_times = []
    all_conds = []
    all_rains = []
    all_temps = []
    all_winds = []
    for i, g in enumerate(groups):
        day = datetime.now() + timedelta(days=i) - timedelta(days=prev_day)
        day = day.replace(minute=0, second=0, microsecond=0)
        times = [
            day.replace(hour=int(l.text.strip()))
            for l in g.find_all("li", class_="time")
        ]
        _conds = [
            l["src"].split("/")[-1].split(".")[0]
            for l in g.select("li.weather img", class_="wx__icon")
        ]

        conds = [convert_code2condition(c) for c in _conds]
        rains = [
            l.text.strip().split("ミリ")[0] for l in g.find_all("li", class_="rain")
        ]
        temps = [l.text.strip().split("℃")[0] for l in g.find_all("li", class_="temp")]
        winds = [l.text.strip().split("m")[0] for l in g.find_all("li", class_="wind")]
        for dt, c, r, t, w in zip(times, conds, rains, temps, winds):
            if dt > datetime.now():
                all_times.append(dt.strftime("%Y-%m-%d %H:%M:%S"))
                all_conds.append(c)
                all_rains.append(r)
                all_temps.append(t)
                all_winds.append(w)
    out = {
        "last_update": datetime.now().strftime("%Y-%m-%d %H:%M:%S"),
        "datetime": all_times,
        "condition": all_conds,
        "rain": all_rains,
        "temperature": all_temps,
        "wind": all_winds,
    }
    return out


def update_today_temperatures(daily_forecast, hourly_forecast, current_temperature):
    today = datetime.strptime(
        daily_forecast["datetime"][0], "%Y-%m-%d %H:%M:%S"
    ).date()
    today_temps = []
    try:
        float(current_temperature)
    except ValueError:
        logger.warning(f"Skipping invalid current temperature: {current_temperature}")
    else:
        today_temps.append(current_temperature)

    for forecast_time, temperature in zip(
        hourly_forecast["datetime"], hourly_forecast["temperature"]
    ):
        forecast_datetime = datetime.strptime(forecast_time, "%Y-%m-%d %H:%M:%S")
        is_today = forecast_datetime.date() == today
        is_tomorrow_midnight = forecast_datetime == datetime.combine(
            today + timedelta(days=1), datetime.min.time()
        )
        if not is_today and not is_tomorrow_midnight:
            continue
        try:
            float(temperature)
        except ValueError:
            logger.warning(
                f"Skipping invalid hourly temperature for {forecast_time}: {temperature}"
            )
            continue
        today_temps.append(temperature)

    if not today_temps:
        logger.warning(
            "No valid hourly temperatures found for today; keeping daily forecast."
        )
        return

    daily_forecast["temperature_high"][0] = max(today_temps, key=float)
    daily_forecast["temperature_low"][0] = min(today_temps, key=float)


def convert_code2condition(code):
    if code in code2condition:
        cond = code2condition[code]
    else:
        logger.warning(
            f"Unknown condition code: {code}. Please check the icon following URL."
        )
        logger.warning(f"https://gvs.weathernews.jp/onebox/img/wxicon/{code}.png")
        cond = "exceptional"
    return cond


def get_soup(url):
    response = requests.get(url)
    if response.status_code == 200:
        soup = BeautifulSoup(response.text, "html.parser")
    else:
        logger.Error(f"Failed to retrieve the page: {response.status_code}")
        raise Exception(f"Error fetching the page: {response.status_code}")
    return soup


def publish(client: mqtt.Client, topic: str, payload: dict, qos: int = 1):
    """
    MQTTブローカーにデータをパブリッシュする
    """
    if not isinstance(payload, dict):
        raise TypeError("Payload must be a dictionary")

    # JSON形式に変換してパブリッシュ
    payload = json.dumps(payload, ensure_ascii=False, indent=2)
    client.publish(topic, payload=payload, qos=qos, retain=True)


def on_connect(client, userdata, flags, reason_code, properties):
    """
    接続時のコールバック関数
    """
    if reason_code == 0:
        logger.info("接続成功： " + str(reason_code))
    else:
        logger.info("接続失敗： " + str(reason_code))


def connect_mqtt(host: str, port: int, username: str, passwd: str) -> mqtt.Client:
    """
    ブローカーへの接続
    """
    client = mqtt.Client(mqtt.CallbackAPIVersion.VERSION2)
    client.username_pw_set(username, passwd)  # 認証情報を設定
    # コールバック関数を登録
    client.on_connect = on_connect

    # ブローカーに接続
    client.connect(host, port)
    return client


if __name__ == "__main__":
    main()
