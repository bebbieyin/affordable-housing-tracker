## [1.15.4](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.15.3...v1.15.4) (2026-11-17)


### Bug Fixes

* suppress repeated alerts for never-observed projects ([b9cb90a](https://github.com/bebbieyin/affordable-housing-tracker/commit/b9cb90ad286a42da99e0bdfa65e16dfed00503a4))

## [1.15.3](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.15.2...v1.15.3) (2026-10-22)


### Bug Fixes

* allow projects to load from rumahwatch.com ([dd0af9f](https://github.com/bebbieyin/affordable-housing-tracker/commit/dd0af9faceb95cc83886065d593a5a940a085114))

## [1.15.2](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.15.1...v1.15.2) (2026-10-22)


### Bug Fixes

* CU-z8tj1hpcnw - make quiet-day Telegram deliveries optional ([7a8bae4](https://github.com/bebbieyin/affordable-housing-tracker/commit/7a8bae45499eb81a571a5cdc778b9971ddf00271))

## [1.15.1](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.15.0...v1.15.1) (2026-10-21)


### Bug Fixes

* report collection failures and enable Telegram channel link ([7f51f41](https://github.com/bebbieyin/affordable-housing-tracker/commit/7f51f413c1305fef89181b66ccff02196deee961))

# [1.15.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.14.1...v1.15.0) (2026-10-21)


### Features

* deprecate projects after three failed collection runs ([7280fef](https://github.com/bebbieyin/affordable-housing-tracker/commit/7280fef55ce272103189e72b1cef4518140c6e0b))

## [1.14.1](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.14.0...v1.14.1) (2026-10-18)


### Bug Fixes

* CU-z8tj1hmw73 - remove subscriber message blocker on failed retrieval status ([3c8e461](https://github.com/bebbieyin/affordable-housing-tracker/commit/3c8e461e4b1ccded566c224de461d05204f15b14))

# [1.14.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.13.0...v1.14.0) (2026-10-17)


### Features

* send subscribers a daily message when no project alerts are available ([c215a14](https://github.com/bebbieyin/affordable-housing-tracker/commit/c215a1499f52c7e36d032bbf30a75f0da9bb3dee))

# [1.13.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.12.4...v1.13.0) (2026-10-17)


### Features

* CU-z8tj1hgy37 - refine telegram alerts and a new label ([9d7d745](https://github.com/bebbieyin/affordable-housing-tracker/commit/9d7d7455063ffcb2c5bda8fda3eba9a140b5c53e))
* CU-z8tj1hmt46 - serve dashboard snapshots and add production collection command ([e0bdad6](https://github.com/bebbieyin/affordable-housing-tracker/commit/e0bdad6ea1bce3547744322a5ba5d3a37b934fec))
* CU-z8tj1hmt46 report collection success and subscriber deliveries ([ddd8198](https://github.com/bebbieyin/affordable-housing-tracker/commit/ddd8198fe7124d8d342cfc93f60d3dadb0423967))
* format subscriber alerts and link to Rumah Watch ([57031bd](https://github.com/bebbieyin/affordable-housing-tracker/commit/57031bd35f0e0a720137e7b57ee02b201bef7bb7))


### Performance Improvements

* CU-z8tj1hmt46 - delete logs more than 6 months ([e89ac5f](https://github.com/bebbieyin/affordable-housing-tracker/commit/e89ac5f17e9d4d696a3b8db4328bf5f2fdf8938e))
* CU-z8tj1hmt46 - improve telegram message format ([efc32ce](https://github.com/bebbieyin/affordable-housing-tracker/commit/efc32ce84de84677f3ff91c73d642209d64ed8cb))
* CU-z8tj1hmt46 - just deploy for entire deployment process ([82c9fde](https://github.com/bebbieyin/affordable-housing-tracker/commit/82c9fde11a7909f3b0159730cfb60feef38f55cb))

## [1.12.4](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.12.3...v1.12.4) (2026-10-16)


### Bug Fixes

* allow concurrent HTTP requests on the single Functions instance ([4542a77](https://github.com/bebbieyin/affordable-housing-tracker/commit/4542a779f971a43708f19add2a2d4d9ec7b5104f))

## [1.12.3](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.12.2...v1.12.3) (2026-10-16)


### Bug Fixes

* bound SQL login attempts and log connection progress ([d670a38](https://github.com/bebbieyin/affordable-housing-tracker/commit/d670a38a60877b11b03a3d7b5bc4bc99128e11ae))

## [1.12.2](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.12.1...v1.12.2) (2026-10-16)


### Bug Fixes

* wait for the approved backend revision after deployment ([e2f8685](https://github.com/bebbieyin/affordable-housing-tracker/commit/e2f86854734d8c023b820bfcb27eb79a1d9e7cb1))

## [1.12.1](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.12.0...v1.12.1) (2026-10-16)


### Bug Fixes

* match GitHub immutable identity subjects ([56a9aff](https://github.com/bebbieyin/affordable-housing-tracker/commit/56a9aff2cb1fe994d4d0ae3f557e22e2f794ea9a))
* retry scheduled collection after SQL cold starts ([b5a0a76](https://github.com/bebbieyin/affordable-housing-tracker/commit/b5a0a763f2a75a6a72c647f3e762adeb0f30c2f7))

# [1.12.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.11.0...v1.12.0) (2026-10-16)


### Bug Fixes

* apply only the reviewed Terraform plan ([1e09bea](https://github.com/bebbieyin/affordable-housing-tracker/commit/1e09bea0cf4585f0b5f9594319bcd31e1fd41104))
* retain delivery failure evidence after retry ([c63826d](https://github.com/bebbieyin/affordable-housing-tracker/commit/c63826d23666415c79d4914f243f09ce834ecf60))
* use separate subscriber bot configuration ([fefa924](https://github.com/bebbieyin/affordable-housing-tracker/commit/fefa924f97b828d4445d08bfb1483f27529515bb))


### Features

* CU-z8tj1hfjd7 - automate collection and prepare production rollout ([1522c55](https://github.com/bebbieyin/affordable-housing-tracker/commit/1522c55089cb3e941004e38f31131812a510eead))
* CU-z8tj1hgjum - improve housing guide ([ed8e6bb](https://github.com/bebbieyin/affordable-housing-tracker/commit/ed8e6bb7761c97e20264103ac4d8706c3b4f0273))
* CU-z8tj1hgjum - improve scraper to add project details ([8fc7b9a](https://github.com/bebbieyin/affordable-housing-tracker/commit/8fc7b9a651ed0db696cbbae7a0f1a16ee889ee4d))

# [1.11.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.10.0...v1.11.0) (2026-10-13)


### Bug Fixes

* keep Rumah Selangorku projects with unreadable map coordinates ([3def101](https://github.com/bebbieyin/affordable-housing-tracker/commit/3def1018f18b2e11e3eeaec37c4029feabf881f7))


### Features

* collect Rumah Selangorku project images ([2967741](https://github.com/bebbieyin/affordable-housing-tracker/commit/2967741dc2a7465cfd91de889937dffe5cb0b0b8))
* send collector failure alerts to Telegram ([c1d3b53](https://github.com/bebbieyin/affordable-housing-tracker/commit/c1d3b53b51dc1db7773411cf4baee12b7a4d1226))

# [1.10.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.9.0...v1.10.0) (2026-10-13)


### Features

* CU-z8tj1hfjf2 build official housing scheme guide ([6bad7ba](https://github.com/bebbieyin/affordable-housing-tracker/commit/6bad7baaea4b4558b09567fe7cdaee3dc1496fa8))

# [1.9.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.8.0...v1.9.0) (2026-10-13)


### Features

* CU-z8tj1hfjd5 improve project dashboard ([1fa77ba](https://github.com/bebbieyin/affordable-housing-tracker/commit/1fa77ba4523e05f34b57892fb45c9ea005751421))

# [1.8.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.7.0...v1.8.0) (2026-10-13)


### Features

* CU-z8tj1hfjf0 build listing and history APIs ([fbfeb6c](https://github.com/bebbieyin/affordable-housing-tracker/commit/fbfeb6cdd8c8d347c08219fc23eb7d81de5f341b))

# [1.7.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.6.0...v1.7.0) (2026-10-13)


### Features

* CU-z8tj1hfjez orchestrate collection and expose source health ([087f499](https://github.com/bebbieyin/affordable-housing-tracker/commit/087f49922b1bf56c272c0db598707538f48d1681))

# [1.6.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.5.0...v1.6.0) (2026-10-13)


### Features

* CU-z8tj1hfjc8 collect Residensi Madani projects ([d68d30f](https://github.com/bebbieyin/affordable-housing-tracker/commit/d68d30fd19bdab28f687ffd00a88db10cfc4531c))

# [1.5.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.4.0...v1.5.0) (2026-10-13)


### Bug Fixes

* CU-z8tj1hfjcb include PR1MA sale and limited-unit listings ([236bac6](https://github.com/bebbieyin/affordable-housing-tracker/commit/236bac68eac6814645eee9cbe9efbc5826ff02cb))


### Features

* CU-z8tj1hfjcb prepare PR1MA Central Region collector ([a74adb1](https://github.com/bebbieyin/affordable-housing-tracker/commit/a74adb182637306ea10859e21f31e37d5fc318b0))

# [1.4.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.3.0...v1.4.0) (2026-10-12)


### Bug Fixes

* CU-z8tj1hfjc2 size project card images and restore hero art rule ([74be999](https://github.com/bebbieyin/affordable-housing-tracker/commit/74be99944a891edef54a0429d7f3c777b7fd007e))


### Features

* CU-z8tj1hfjc2 add Residensi Wilayah collector ([833142b](https://github.com/bebbieyin/affordable-housing-tracker/commit/833142bd3cf82873a407baf5aeffcea4352ff513))
* CU-z8tj1hfjc2 show Residensi Wilayah images on project cards ([dea34c0](https://github.com/bebbieyin/affordable-housing-tracker/commit/dea34c04df93f242057e7de5485603b1ba4becea))

# [1.3.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.2.0...v1.3.0) (2026-10-12)


### Features

* CU-z8tj1hfjcz - collect LPHS housing projects ([f6c439a](https://github.com/bebbieyin/affordable-housing-tracker/commit/f6c439a8695d6bd9f88601b4370c180c928859b9))
* CU-z8tj1hfjcz connect dashboard to stored housing listings ([e3087a0](https://github.com/bebbieyin/affordable-housing-tracker/commit/e3087a0085e57dfd1209ea45a7d64d90f7055255))

# [1.2.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.1.0...v1.2.0) (2026-10-12)


### Features

* CU-z8tj1hfjaq - add collector foundation and offline fixtures ([b828a74](https://github.com/bebbieyin/affordable-housing-tracker/commit/b828a74c5cf130f7830bb172e499c1906d8197cd))

# [1.1.0](https://github.com/bebbieyin/affordable-housing-tracker/compare/v1.0.0...v1.1.0) (2026-10-12)


### Bug Fixes

* CU-z8tj1hfjey - connect SQL tests to the published IPv4 port ([94b1b5a](https://github.com/bebbieyin/affordable-housing-tracker/commit/94b1b5afebe15ee8d2d84fe82b74eb74652b81e6))
* CU-z8tj1hfjey - lock Terraform providers for Linux CI ([acc006e](https://github.com/bebbieyin/affordable-housing-tracker/commit/acc006e4a7e29897fcf8d6d77b24a4405fc0a92e))


### Features

* CU-z8tj1hfjey - add SQL observation persistence and provision Azure ([f4303f8](https://github.com/bebbieyin/affordable-housing-tracker/commit/f4303f85841be523a01cc50b9d8a23d28494545f))

# 1.0.0 (2026-10-12)


### Features

* CU-z8tj1hfjex - scaffold Azure Functions application ([bfd2d6b](https://github.com/bebbieyin/affordable-housing-tracker/commit/bfd2d6b972c35a1f5c6c620a21cc5709e0fbc2c9))
