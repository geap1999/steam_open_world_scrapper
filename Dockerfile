# The scraper (Selenium + requests + BeautifulSoup) and the dashboard (Dash), in one image.
FROM python:3.12-slim

# Chromium and its driver, for the Selenium step of main.py
RUN apt-get update \
 && apt-get install -y --no-install-recommends chromium chromium-driver fonts-dejavu-core \
 && rm -rf /var/lib/apt/lists/*

# where Chromium is (steam/browser.py reads it), and a dashboard reachable from outside the container
ENV PYTHONUNBUFFERED=1 \
    CHROME_BIN=/usr/bin/chromium \
    CHROMEDRIVER=/usr/bin/chromedriver \
    HOST=0.0.0.0 \
    PORT=8050

WORKDIR /app
COPY requirements.txt .
RUN pip install --no-cache-dir -r requirements.txt

# the code AND the data already collected (output/): the dashboard works without contacting Steam
COPY . .

EXPOSE 8050
CMD ["python", "dashboard.py"]
