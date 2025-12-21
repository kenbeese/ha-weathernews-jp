# Home AssistantにWeather Newsの天気を表示
## 仕組み
Home assisttantのアドオン Mosquitto brokerにスクレイピングした天気情報を格納。

mqtt sensorとして天気情報をhome assistantに格納。

template weatherを設定して、mqtt sensorにある天気情報を読み出す。

# mosquitto brokerに天気情報をpublish

1. config_template.ymlを自分の環境に合わせて変更して、config.ymlとして保存する。

   broker, port, username, passwordはMosquitto brokerの設定に合わせる。
   topicは他と被らなければOK。weathernews_urlはスクレイピングした場所のurl。
2. main.pyを実行する。

   設定したtopicにスクレイピングした結果が格納されるはず。
3. 動くことを確認したら、crontabとかで自動実行する。1実行1アクセスなので、過度なアクセスにならないように。

4. soup.pklに最後に実行したときのweb-pageの構造化データが格納されているのでdebug時はこれを使うと便利。--debugオプションをつけるとデフォルトでこれを使う。

# Home Assistantの設定
mqtt sensorとしてスクレイピングした情報をHome Assistantへ入れる設定。

下記をconfiguration.yamlに追記。`state_topic`, `json_attributes_topic`の`home/weather`はconfig.ymlを変更している場合は変更する。`unique_id`も適当に生成した値を使う。

```yml
mqtt:
  sensor:
    - name: "current_weather"
      unique_id: "d4e5f6g7-h8i9-j0k1-l2m3-n4o5p6q7r8s9"
      state_topic: "home/weather/current"
      value_template: "{{ value_json['condition'] }}"
      json_attributes_topic: "home/weather/current"
      json_attributes_template: "{{ value_json | tojson }}"

    - name: "hourly_forecast"
      unique_id: "a1b2c3d4-e5f6-7g8h-9i0j-k1l2m3n4o5p6"
      state_topic: "kenbeese/weather/hourly"
      value_template: "{{ value_json['last_update'] }}"
      json_attributes_topic: "home/weather/hourly"
      json_attributes_template: "{{ value_json | tojson }}"

    - name: "daily_forecast"
      unique_id: "b1c2d3e4-f5g6-h7i8-j9k0-l1m2n3o4p5q6"
      state_topic: "home/weather/daily"
      value_template: "{{ value_json['last_update'] }}"
      json_attributes_topic: "home/weather/daily"
      json_attributes_template: "{{ value_json | tojson }}"
```

# Home Assistantの設定
mqtt sensorの情報から天気のエンティティを作るtemplate weatherの設定。

下記をconfiguration.yamlに追加。
`unique_id`は適宜生成して変更すること。

```yml
template:
- weather:
    - name: "自宅周辺天気 by WeatherNews"
      default_entity_id: weather.myhome_by_weathernews
      unique_id: "f8b3c0d2-4e1a-4b6c-9f5d-7e8b9c0d1e2f"
      condition_template: "{{ states('sensor.current_weather') }}"
      temperature_template: "{{ state_attr('sensor.current_weather', 'temperature') | float }}"
      humidity_template: "{{state_attr('sensor.current_weather', 'humidity') | float}}"
      pressure_template: "{{state_attr('sensor.current_weather', 'pressure') | float}}"
      pressure_unit: "hPa"
      wind_speed_template: "{{state_attr('sensor.current_weather', 'wind') | float}}"
      wind_speed_unit: "m/s"
      precipitation_unit: "mm"
      forecast_daily_template: |
        [
          {% for datetime in state_attr('sensor.daily_forecast', 'datetime') %}
            {% set temperature = state_attr('sensor.daily_forecast', 'temperature_high')[loop.index0] %}
            {% set templow = state_attr('sensor.daily_forecast', 'temperature_low')[loop.index0] %}
            {% set condition = state_attr('sensor.daily_forecast', 'condition')[loop.index0] %}
            {% set precipitation_probability = state_attr('sensor.daily_forecast', 'rain')[loop.index0] %}
            {"datetime": "{{datetime}}",
            "temperature": {{temperature | float}},
            "templow": {{templow | float}},
            "precipitation_probability": {{precipitation_probability | float}},
            "condition": "{{condition}}" }{% if not loop.last %},{% endif %}
          {% endfor %}
        ]
      forecast_hourly_template: |
        [
          {% for datetime in state_attr('sensor.hourly_forecast', 'datetime') %}
            {% set temperature = state_attr('sensor.hourly_forecast', 'temperature')[loop.index0] %}
            {% set condition = state_attr('sensor.hourly_forecast', 'condition')[loop.index0] %}
            {% set wind_speed = state_attr('sensor.hourly_forecast', 'wind')[loop.index0] %}
            {% set precipitation = state_attr('sensor.hourly_forecast', 'rain')[loop.index0] %}

            {"datetime": "{{datetime}}",
            "temperature": {{temperature | float}},
            "condition": "{{condition}}",
            "wind_speed": {{wind_speed | float}},
            "precipitation": {{precipitation | float}} }{% if not loop.last %},{% endif %}
          {% endfor %}
        ]
```