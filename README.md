# EdgeHub

[![CI](https://github.com/Coopy1997/edgehub/actions/workflows/ci.yml/badge.svg)](https://github.com/Coopy1997/edgehub/actions/workflows/ci.yml)

A small IoT device management platform. Devices publish temperature and humidity over MQTT, a
FastAPI backend validates and stores the readings in PostgreSQL, and a React dashboard shows which
devices are online and how their readings change over time.

![EdgeHub dashboard](docs/dashboard.jpg)

**Live demo:** https://edgehub-two.vercel.app. 


