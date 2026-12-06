# 数据库错误与页面提示

[errors.py](../backend/errors.py) 定义 MySQL 错误和应用层业务码的 HTTP 映射。[circulation.py](../backend/services/circulation.py) 直接映射业务码；[database.py](../backend/database.py) 对可重试数据库异常重试完整事务。[api.js](../frontend/src/api.js) 把 API 返回的字符串 `detail` 交给页面的 [RequestStatus.vue](../frontend/src/components/RequestStatus.vue)。

| MySQL 错误                                   | HTTP       | 页面提示                                                                    |
|----------------------------------------------|------------|-----------------------------------------------------------------------------|
| 1062 唯一键冲突                              | 409        | 唯一编号或名称已存在                                                        |
| 1451 删除被引用记录                          | 409        | 记录已有馆藏、书目或历史引用，无法删除                                      |
| 1452 外键目标缺失                            | 409        | 关联记录不存在                                                              |
| 1265、1406、3819 字段截断、长度或 CHECK 约束 | 422        | 输入不符合数据库约束                                                        |
| 1205、1213 锁超时或死锁                      | 503        | 数据库暂时繁忙，请稍后重试。写事务最多尝试三次，最终响应附 `Retry-After: 1` |
| 1644，已知过程业务码                         | 404 或 409 | 见下表                                                                      |
| 未映射的数据库异常                           | 500        | 请求失败（500）。可定位至 `logs/backend.log`                                |

| 过程业务码                | HTTP | 页面提示                     |
|---------------------------|------|------------------------------|
| `reader_unavailable`      | 404  | 读者不存在或已停用           |
| `copy_missing`            | 404  | 馆藏不存在                   |
| `copy_unavailable`        | 409  | 该馆藏已停用、遗失或报废     |
| `copy_already_borrowed`   | 409  | 该馆藏已经借出               |
| `borrow_limit`            | 409  | 已达到借阅上限               |
| `reserved_for_other`      | 409  | 其他读者在预约队列中优先     |
| `loan_missing`            | 404  | 借阅记录不存在               |
| `already_returned`        | 409  | 该图书已经归还               |
| `renew_unavailable`       | 409  | 该借阅已归还、逾期或暂停流通 |
| `renew_limit`             | 409  | 已达到续借上限               |
| `reservation_unavailable` | 409  | 该图书暂不可预约             |
| `reservation_exists`      | 409  | 已有该图书的待处理预约       |
| `reservation_missing`     | 404  | 预约不存在                   |
| `reservation_closed`      | 409  | 预约已处理                   |

FastAPI 表单或参数校验使用 422 和结构化 `detail`，页面显示「输入格式或范围有误，请检查表单」。访问已失效会话返回 401，并清除标签页中的会话。直接发起登录时，账号或密码错误也返回 401，登录页展示服务端的中文提示。网络连接错误可在同一会话重试。

例如，续借显示「已达到续借上限」时，在浏览器开发者工具的 Network 面板查看 `POST /api/loans/{loan_id}/renew`。响应状态是 409，JSON 的 `detail` 对应业务码 `renew_limit`。可在流通服务的 `renew` 函数中查看续借次数和当前规则的比较。遇到相同 HTTP 状态的多个错误，结合请求路径和 `detail` 定位。[续借路由](../backend/loans.py) · [circulation.py](../backend/services/circulation.py)
