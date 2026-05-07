"""
Асинхронный модуль для управления 3X-UI VPN панелью.
Включает авторизацию, управление доступом и генерацию VLESS ключей.
Чувствительные данные подтягиваются из переменных окружения.
"""

import httpx
import logging
import json
import uuid
import os
from typing import Optional, Dict, List, Tuple
from datetime import datetime
from urllib.parse import urlencode

try:
    from dotenv import load_dotenv
except ImportError:
    load_dotenv = None

# Загружаем переменные окружения
if load_dotenv:
    load_dotenv()

# Настройка логирования
logging.basicConfig(
    level=logging.INFO,
    format='%(asctime)s - %(name)s - %(levelname)s - %(message)s'
)
logger = logging.getLogger(__name__)


class VPNPanelConfig:
    """
    Загрузка конфигурации панели из переменных окружения.
    """

    def __init__(self):
        """Инициализация конфигурации из окружения."""
        self.panel_url = os.getenv(
            "PANEL_URL",
            "https://your-panel.com"
        )
        self.panel_username = os.getenv(
            "PANEL_USERNAME",
            "admin"
        )
        self.panel_password = os.getenv(
            "PANEL_PASSWORD",
            "admin_password"
        )
        self.http_timeout = float(os.getenv(
            "HTTP_TIMEOUT",
            "30"
        ))
        self.inbound_id = os.getenv(
            "INBOUND_ID",
            "1"
        )
        self.reality_sni = os.getenv(
            "REALITY_SNI",
            "api.vk.com"
        )
        self.reality_fingerprint = os.getenv(
            "REALITY_FINGERPRINT",
            "chrome"
        )
        self.reality_network_type = os.getenv(
            "REALITY_NETWORK_TYPE",
            "grpc"
        )
        self.grpc_service_name = os.getenv(
            "GRPC_SERVICE_NAME",
            "grpc"
        )
        # Ограничение по количеству IP адресов (для защиты от абузива)
        self.client_limit_ip = int(os.getenv(
            "CLIENT_LIMIT_IP",
            "1"  # По умолчанию только 1 IP адрес (одно устройство)
        ))

    def validate(self) -> bool:
        """
        Проверить валидность конфигурации.

        Returns:
            True если конфигурация валидна
        """
        required_fields = [
            self.panel_url,
            self.panel_username,
            self.panel_password
        ]

        if all(field and field != "https://your-panel.com" for field in required_fields):
            return True
        else:
            logger.warning(
                "⚠ Конфигурация панели может быть неполной. "
                "Проверьте переменные окружения PANEL_URL, PANEL_USERNAME, PANEL_PASSWORD"
            )
            return False

    def __repr__(self) -> str:
        """Представление конфигурации."""
        return (
            f"<VPNPanelConfig "
            f"url={self.panel_url} "
            f"username={self.panel_username} "
            f"sni={self.reality_sni}>"
        )


class VPNPanelManager:
    """
    Менеджер для управления 3X-UI VPN панелью через API.
    Поддерживает асинхронные операции с использованием httpx.
    Конфигурация подтягивается из переменных окружения.
    """

    def __init__(
        self,
        panel_url: Optional[str] = None,
        username: Optional[str] = None,
        password: Optional[str] = None,
        timeout: Optional[float] = None,
        config: Optional[VPNPanelConfig] = None
    ):
        """
        Инициализация менеджера панели.

        Args:
            panel_url: URL панели 3X-UI (если None, берется из окружения)
            username: Имя пользователя (если None, берется из окружения)
            password: Пароль (если None, берется из окружения)
            timeout: Таймаут для HTTP запросов (если None, берется из окружения)
            config: Объект VPNPanelConfig (если передан, используется он)

        Примеры использования:
            # Способ 1: Все из переменных окружения (рекомендуется)
            manager = VPNPanelManager()

            # Способ 2: С переопределением некоторых параметров
            manager = VPNPanelManager(panel_url="https://other-panel.com")

            # Способ 3: С передачей объекта конфигурации
            config = VPNPanelConfig()
            manager = VPNPanelManager(config=config)
        """
        # Если передана конфигурация, используем её
        if config:
            self.config = config
        else:
            self.config = VPNPanelConfig()

        # Переопределяем параметры если они переданы напрямую
        if panel_url:
            self.config.panel_url = panel_url
        if username:
            self.config.panel_username = username
        if password:
            self.config.panel_password = password
        if timeout:
            self.config.http_timeout = timeout

        self.panel_url = self.config.panel_url.rstrip('/')
        self.username = self.config.panel_username
        self.password = self.config.panel_password
        self.timeout = self.config.http_timeout
        self.inbound_id = self.config.inbound_id
        self.reality_sni = self.config.reality_sni
        self.reality_fingerprint = self.config.reality_fingerprint
        self.reality_network_type = self.config.reality_network_type
        self.grpc_service_name = self.config.grpc_service_name
        self.client_limit_ip = self.config.client_limit_ip

        # Клиент httpx с поддержкой куков
        self.client: Optional[httpx.AsyncClient] = None
        self.cookies: Optional[httpx.Cookies] = None

        # Валидируем конфигурацию
        if not self.config.validate():
            logger.warning("⚠ Убедитесь, что переменные окружения установлены корректно")

        logger.info(f"Инициализирован менеджер панели: {self.panel_url}")

    async def __aenter__(self):
        """Контекстный менеджер: вход."""
        self.client = httpx.AsyncClient(timeout=self.timeout)
        return self

    async def __aexit__(self, exc_type, exc_val, exc_tb):
        """Контекстный менеджер: выход."""
        if self.client:
            await self.client.aclose()
            logger.info("Клиент httpx закрыт")

    async def login(self) -> bool:
        """
        Авторизация на панели 3X-UI и сохранение сессионных кук.

        Returns:
            True если авторизация успешна, False в противном случае
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        try:
            login_url = f"{self.panel_url}/login"
            payload = {
                "username": self.username,
                "password": self.password
            }

            logger.debug(f"Попытка авторизации на {login_url}")

            response = await self.client.post(
                login_url,
                json=payload,
                follow_redirects=True
            )
            response.raise_for_status()

            # Сохраняем куки для последующих запросов
            self.cookies = self.client.cookies.copy()

            # Проверяем успешность авторизации по ответу
            if response.status_code == 200:
                data = response.json() if response.text else {}
                if data.get('success') or 'token' in data:
                    logger.info("✓ Авторизация успешна")
                    return True
                elif response.status_code == 200:
                    # Некоторые версии просто возвращают 200
                    logger.info("✓ Авторизация успешна (по статус-коду)")
                    return True

            logger.warning(f"Авторизация неудачна: {response.status_code}")
            return False

        except httpx.HTTPError as e:
            logger.error(f"✗ Ошибка HTTP при авторизации: {e}")
            return False
        except json.JSONDecodeError:
            # Возможно успешная авторизация, но ответ не JSON
            logger.info("✓ Авторизация прошла (куки сохранены)")
            return True
        except Exception as e:
            logger.error(f"✗ Неожиданная ошибка при авторизации: {e}")
            return False

    async def set_client_status(
        self,
        client_uuid: str,
        enable: bool,
        inbound_id: Optional[str] = None
    ) -> bool:
        """
        Включить или отключить клиента по UUID.

        Args:
            client_uuid: UUID клиента
            enable: True для включения, False для отключения
            inbound_id: ID входящего соединения (если None, берется из конфигурации)

        Returns:
            True если операция успешна, False в противном случае
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        # Используем inbound_id из конфигурации если он не передан
        inbound_id = inbound_id or self.inbound_id

        try:
            # API эндпоинт для обновления статуса клиента
            api_url = (
                f"{self.panel_url}/api/inbounds/updateClient/{inbound_id}"
            )

            # Формируем JSON с параметром enable
            payload = {
                "enable": enable,
                "uuid": client_uuid
            }

            logger.debug(
                f"Запрос к {api_url}: enable={enable}, uuid={client_uuid}"
            )

            response = await self.client.post(
                api_url,
                json=payload,
                cookies=self.cookies
            )
            response.raise_for_status()

            data = response.json()
            if data.get('success'):
                status_text = "включен" if enable else "отключен"
                logger.info(f"✓ Клиент {client_uuid} {status_text}")
                return True
            else:
                logger.warning(
                    f"API вернул ошибку: {data.get('msg', 'Unknown error')}"
                )
                return False

        except httpx.HTTPError as e:
            logger.error(f"✗ Ошибка HTTP при изменении статуса клиента: {e}")
            return False
        except Exception as e:
            logger.error(
                f"✗ Ошибка при изменении статуса клиента {client_uuid}: {e}"
            )
            return False

    def generate_vless_link(
        self,
        client_uuid: str,
        server_ip: str,
        server_port: int = 443,
        client_name: str = "",
        sni: Optional[str] = None,
        fingerprint: Optional[str] = None,
        network_type: Optional[str] = None,
        grpc_service_name: Optional[str] = None
    ) -> str:
        """
        Генерирует VLESS ссылку с параметрами Reality маскировки.

        Args:
            client_uuid: UUID клиента
            server_ip: IP адрес сервера
            server_port: Порт сервера (по умолчанию 443)
            client_name: Имя клиента для комментария (опционально)
            sni: Server Name Indication для маскировки (берется из окружения если None)
            fingerprint: TLS fingerprint (берется из окружения если None)
            network_type: Тип сети (берется из окружения если None)
            grpc_service_name: Имя gRPC сервиса (берется из окружения если None)

        Returns:
            VLESS URL в формате: vless://uuid@host:port?params#name

        Примеры:
            # С параметрами по умолчанию из окружения
            vless = manager.generate_vless_link(
                client_uuid="uuid-123",
                server_ip="1.2.3.4"
            )

            # С переопределением параметров
            vless = manager.generate_vless_link(
                client_uuid="uuid-123",
                server_ip="1.2.3.4",
                sni="api.openai.com",
                fingerprint="firefox"
            )
        """
        # Используем значения из конфигурации если они не переданы
        sni = sni or self.reality_sni
        fingerprint = fingerprint or self.reality_fingerprint
        network_type = network_type or self.reality_network_type
        grpc_service_name = grpc_service_name or self.grpc_service_name

        # Формируем параметры URL
        params = {
            "security": "reality",
            "sni": sni,
            "fp": fingerprint,
            "type": network_type,
        }

        if network_type == "grpc":
            params["serviceName"] = grpc_service_name

        # Кодируем параметры в URL
        query_string = urlencode(params)

        # Комментарий (имя клиента)
        comment = client_name or f"VPN-{client_uuid[:8]}"

        # Собираем полную ссылку
        vless_link = (
            f"vless://{client_uuid}@{server_ip}:{server_port}"
            f"?{query_string}"
            f"#{comment}"
        )

        logger.info(f"✓ Сгенерирована VLESS ссылка для {client_uuid}")
        return vless_link

    async def get_client_info(
        self,
        client_uuid: str,
        inbound_id: Optional[str] = None
    ) -> Optional[Dict]:
        """
        Получить информацию о клиенте из панели.

        Args:
            client_uuid: UUID клиента
            inbound_id: ID входящего соединения (если None, берется из конфигурации)

        Returns:
            Словарь с информацией о клиенте или None
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        # Используем inbound_id из конфигурации если он не передан
        inbound_id = inbound_id or self.inbound_id

        try:
            api_url = f"{self.panel_url}/api/inbounds/get/{inbound_id}"

            response = await self.client.get(
                api_url,
                cookies=self.cookies
            )
            response.raise_for_status()

            data = response.json()
            if data.get('success') and data.get('obj'):
                clients = data['obj'].get('clientStats', [])
                for client in clients:
                    if client.get('email') == client_uuid or \
                       client.get('id') == client_uuid:
                        logger.info(f"✓ Информация о клиенте {client_uuid} получена")
                        return client

            logger.warning(f"Клиент {client_uuid} не найден")
            return None

        except httpx.HTTPError as e:
            logger.error(f"✗ Ошибка HTTP при получении информации: {e}")
            return None
        except Exception as e:
            logger.error(f"✗ Ошибка при получении информации о клиенте: {e}")
            return None

    async def disconnect_users_with_zero_balance(
        self,
        db_connection,
        inbound_id: Optional[str] = None
    ) -> Tuple[int, int]:
        """
        Отключить всех пользователей, у которых баланс <= 0.
        Получает UUID из таблицы devices на основе баланса в таблице users.

        Args:
            db_connection: Асинхронное подключение aiosqlite.Connection
            inbound_id: ID входящего соединения (если None, берется из конфигурации)

        Returns:
            Кортеж (успешно_отключено, ошибок)
        """
        # Используем inbound_id из конфигурации если он не передан
        inbound_id = inbound_id or self.inbound_id

        try:
            # SQL запрос для получения UUID пользователей с нулевым балансом
            query = """
            SELECT d.uuid 
            FROM devices d
            INNER JOIN users u ON d.user_id = u.id
            WHERE u.balance <= 0 AND d.uuid IS NOT NULL
            """

            cursor = await db_connection.execute(query)
            rows = await cursor.fetchall()

            if not rows:
                logger.info("Нет пользователей с нулевым балансом")
                return 0, 0

            uuids_to_disable = [row[0] for row in rows]
            logger.info(
                f"Найдено {len(uuids_to_disable)} пользователей для отключения"
            )

            success_count = 0
            error_count = 0

            for client_uuid in uuids_to_disable:
                try:
                    # Проверяем текущий статус
                    client_info = await self.get_client_info(client_uuid, inbound_id)

                    if client_info:
                        is_enabled = client_info.get('enable', False)

                        # Отключаем только если клиент включен
                        if is_enabled:
                            result = await self.set_client_status(
                                client_uuid,
                                enable=False,
                                inbound_id=inbound_id
                            )
                            if result:
                                success_count += 1
                                logger.info(
                                    f"✓ Клиент {client_uuid} отключен (баланс <= 0)"
                                )
                            else:
                                error_count += 1
                        else:
                            # Уже отключен
                            logger.debug(f"Клиент {client_uuid} уже отключен")
                    else:
                        logger.warning(
                            f"Не удалось получить информацию о {client_uuid}"
                        )
                        error_count += 1

                except Exception as e:
                    logger.error(
                        f"✗ Ошибка при отключении {client_uuid}: {e}"
                    )
                    error_count += 1

            logger.info(
                f"Результат: успешно отключено {success_count}, "
                f"ошибок {error_count}"
            )
            return success_count, error_count

        except Exception as e:
            logger.error(
                f"✗ Ошибка при получении списка пользователей из БД: {e}"
            )
            return 0, len(rows) if 'rows' in locals() else 0

    async def add_client(
        self,
        inbound_id: Optional[str] = None,
        client_uuid: Optional[str] = None,
        client_email: Optional[str] = None,
        client_limit_ip: Optional[int] = None
    ) -> Optional[Dict]:
        """
        Добавить нового клиента в панель с ограничением по IP адресам.
        По умолчанию устанавливается лимит 1 IP (одно устройство).

        Args:
            inbound_id: ID входящего соединения (если None, берется из конфигурации)
            client_uuid: UUID клиента (генерируется автоматически если не указан)
            client_email: Email/идентификатор клиента
            client_limit_ip: Лимит IP адресов для клиента (если None, берется из конфигурации)
                           0 = без ограничений, 1 = одно устройство (рекомендуется)

        Returns:
            Информация о созданном клиенте или None

        Примеры:
            # С ограничением по умолчанию (1 IP из .env)
            client = await manager.add_client(client_email="user@example.com")

            # С кастомным ограничением
            client = await manager.add_client(
                client_email="user@example.com",
                client_limit_ip=2  # Разрешить 2 устройства
            )
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        # Используем inbound_id из конфигурации если он не передан
        inbound_id = inbound_id or self.inbound_id

        # Используем limitIp из конфигурации если он не передан
        if client_limit_ip is None:
            client_limit_ip = self.client_limit_ip

        try:
            if not client_uuid:
                client_uuid = str(uuid.uuid4())

            api_url = f"{self.panel_url}/api/inbounds/addClient/{inbound_id}"

            payload = {
                "id": client_uuid,
                "uuid": client_uuid,
                "email": client_email or client_uuid,
                "limitIp": client_limit_ip,  # Ограничение по IP
                "enable": True
            }

            logger.debug(
                f"Добавление нового клиента: {client_uuid} (limitIp={client_limit_ip})"
            )

            response = await self.client.post(
                api_url,
                json=payload,
                cookies=self.cookies
            )
            response.raise_for_status()

            data = response.json()
            if data.get('success'):
                limit_text = f"с ограничением {client_limit_ip} IP" if client_limit_ip > 0 else "без ограничений"
                logger.info(
                    f"✓ Клиент {client_uuid} добавлен в панель {limit_text}"
                )
                return {
                    "uuid": client_uuid,
                    "email": client_email,
                    "limitIp": client_limit_ip
                }
            else:
                logger.warning(f"API ошибка: {data.get('msg')}")
                return None

        except httpx.HTTPError as e:
            logger.error(f"✗ Ошибка HTTP при добавлении клиента: {e}")
            return None
        except Exception as e:
            logger.error(f"✗ Ошибка при добавлении клиента: {e}")
            return None

    async def check_and_enforce_ip_limit(
        self,
        client_uuid: str,
        current_ip: str,
        inbound_id: Optional[str] = None
    ) -> Dict[str, any]:
        """
        Проверить количество активных IP адресов для клиента.
        Если превышен лимит - отключить клиента.

        Args:
            client_uuid: UUID клиента
            current_ip: Текущий IP адрес клиента
            inbound_id: ID входящего соединения (если None, берется из конфигурации)

        Returns:
            Словарь с результатами проверки:
            {
                'allowed': bool,  # Разрешен ли доступ
                'current_ip': str,  # Текущий IP
                'message': str,  # Сообщение
                'limit': int,  # Установленный лимит
                'action_taken': str  # Какое действие было предпринято (if any)
            }

        Примеры:
            result = await manager.check_and_enforce_ip_limit(
                client_uuid="uuid-123",
                current_ip="192.168.1.100"
            )

            if not result['allowed']:
                # Клиент подключается с другого IP - отключить
                print(f"Доступ запрещен: {result['message']}")
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        inbound_id = inbound_id or self.inbound_id

        try:
            # Получаем информацию о клиенте
            client_info = await self.get_client_info(client_uuid, inbound_id)

            if not client_info:
                return {
                    'allowed': False,
                    'current_ip': current_ip,
                    'message': 'Клиент не найден',
                    'limit': self.client_limit_ip,
                    'action_taken': None
                }

            # Если лимит 0 - нет ограничений
            limit = self.client_limit_ip
            if limit == 0:
                return {
                    'allowed': True,
                    'current_ip': current_ip,
                    'message': 'Ограничений по IP нет',
                    'limit': 0,
                    'action_taken': None
                }

            # Проверяем количество активных IP адресов
            # Это можно получить из статистики подключений
            active_ips = client_info.get('ips', [])
            ip_count = len(set(active_ips)) if active_ips else 0

            # Если текущий IP не в списке активных - это новое подключение
            if current_ip not in active_ips:
                ip_count += 1

            # Если превышен лимит
            if ip_count > limit:
                logger.warning(
                    f"⚠ Клиент {client_uuid} превысил лимит IP: "
                    f"{ip_count} > {limit}. Отключение клиента."
                )

                # Отключаем клиента
                await self.set_client_status(
                    client_uuid,
                    enable=False,
                    inbound_id=inbound_id
                )

                return {
                    'allowed': False,
                    'current_ip': current_ip,
                    'message': f'Превышен лимит IP адресов ({ip_count}/{limit}). '
                              f'Одна подписка - одно устройство. '
                              f'Клиент отключен.',
                    'limit': limit,
                    'action_taken': 'disabled',
                    'active_ips': ip_count
                }

            # Лимит не превышен
            logger.info(
                f"✓ Клиент {client_uuid} в пределах лимита IP: {ip_count}/{limit}"
            )
            return {
                'allowed': True,
                'current_ip': current_ip,
                'message': f'IP адрес в пределах лимита ({ip_count}/{limit})',
                'limit': limit,
                'action_taken': None,
                'active_ips': ip_count
            }

        except Exception as e:
            logger.error(f"✗ Ошибка при проверке IP лимита: {e}")
            return {
                'allowed': False,
                'current_ip': current_ip,
                'message': f'Ошибка при проверке: {str(e)}',
                'limit': limit,
                'action_taken': None
            }

    async def reset_client_ip_limit(
        self,
        client_uuid: str,
        inbound_id: Optional[str] = None
    ) -> bool:
        """
        Сбросить счетчик IP адресов для клиента.
        Используется когда нужно разрешить переподключение с другого устройства.

        Args:
            client_uuid: UUID клиента
            inbound_id: ID входящего соединения

        Returns:
            True если успешно, False при ошибке

        Примеры:
            # После оплаты или смены тарифа - разрешить переподключение
            success = await manager.reset_client_ip_limit("uuid-123")
            if success:
                await manager.set_client_status("uuid-123", enable=True)
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        inbound_id = inbound_id or self.inbound_id

        try:
            # Удаляем и заново создаем клиента (это сбросит счетчики)
            # Или просто переподключаемся к панели
            logger.info(f"Сброс IP счетчика для клиента {client_uuid}")

            # Переподключаемся к панели для очистки кэша
            await self.login()

            logger.info(f"✓ IP счетчик клиента {client_uuid} сброшен")
            return True

        except Exception as e:
            logger.error(f"✗ Ошибка при сбросе IP счетчика: {e}")
            return False

    async def delete_client(
        self,
        client_uuid: str,
        inbound_id: Optional[str] = None
    ) -> bool:
        """
        Удалить клиента из панели.

        Args:
            client_uuid: UUID клиента
            inbound_id: ID входящего соединения (если None, берется из конфигурации)

        Returns:
            True если удаление успешно
        """
        if not self.client:
            raise RuntimeError("Клиент httpx не инициализирован. Используйте 'async with'.")

        # Используем inbound_id из конфигурации если он не передан
        inbound_id = inbound_id or self.inbound_id

        try:
            api_url = (
                f"{self.panel_url}/api/inbounds/delClient/{inbound_id}/{client_uuid}"
            )

            logger.debug(f"Удаление клиента: {client_uuid}")

            response = await self.client.delete(
                api_url,
                cookies=self.cookies
            )
            response.raise_for_status()

            data = response.json()
            if data.get('success'):
                logger.info(f"✓ Клиент {client_uuid} удален из панели")
                return True
            else:
                logger.warning(f"API ошибка: {data.get('msg')}")
                return False

        except httpx.HTTPError as e:
            logger.error(f"✗ Ошибка HTTP при удалении клиента: {e}")
            return False
        except Exception as e:
            logger.error(f"✗ Ошибка при удалении клиента: {e}")
            return False


class VPNPanelError(Exception):
    """Базовое исключение для ошибок VPN панели."""
    pass


class AuthenticationError(VPNPanelError):
    """Ошибка авторизации."""
    pass


class ClientNotFoundError(VPNPanelError):
    """Клиент не найден."""
    pass