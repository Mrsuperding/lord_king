# TestAgent2.0自定义流程配置指南

默认场景下，用例视图选择好用例，确认好脚本的保存路径后，会按照以下的流程来生成用例脚本：
生成框架脚本（复用的1.0场景的脚本框架生成） -> 生成用例脚本（调用script_generate.md）

实际应用中，不同的业务场景会需要不同的流程，比如不需要脚本框架，直接生成脚本，或者通过自定义的skill去生成框架、生成脚本。此时就可以通过以下的配置来自定义流程

## 自定义流程

1、在项目空间中的.testagent目录下，新建 testagent.json文件

2、将以下配置示例的内容复制到新建的testagent.json文件中

**配置示例**

```json
{
  "script_generate_steps": [
    {
      "name": "生成框架脚本",
      "type": "internal-action",
      "command": "framework_generate",
      "arguments": ""
    },
    {
      "name": "生成用例脚本",
      "type": "command",
      "command": "script_generate",
      "arguments": "$framework_script_path $target_path"
    }
  ],
  "script_generate_mode": "serial",
  "case_operation_menu": [
    {
      "name": "自定义用例操作菜单",
      "steps": [
        {
          "name": "生成用例脚本",
          "type": "command",
          "command": "script_generate",
          "arguments": "$framework_script_path $target_path"
        }
      ]
    }
  ],
  "file_operation_menu": [
    {
      "name": "自定义文件操作菜单",
      "steps": [
        {
          "name": "生成用例脚本",
          "type": "command",
          "command": "script_generate",
          "arguments": "$framework_script_path $target_path"
        }
      ]
    }
  ]
}
```

并行配置
```json
{
  "script_generate_steps": [
    {
      "name": "生成框架脚本",
      "type": "internal-action",
      "command": "framework_generate",
      "arguments": ""
    },
    {
      "name": "生成用例脚本",
      "type": "command",
      "command": "script_generate_parallel",
      "arguments": "$framework_script_path $target_path"
    }
  ],
  "script_generate_mode": "parallel"
}
```
**配置说明**
流程列表

* script_generate_steps：每一个对象，表示一个阶段。整个生成流程，从上到下执行。多用例生成场景默认串行执行
* script_generate_mode: 批量生成用例的生成模式，serial串行，parallel并行
* case_operation_menu：自定义用例操作菜单
* file_operation_menu：自定义文件操作菜单

> **⚠️ 注意：**
> 自定义流程中如果使用’生成框架脚本‘，必须放在第一个步骤中，否则得到结果可能不符合预期。

阶段对象：

* name：生成过程中在副屏中展示的阶段名称
* type：标识该阶段的类型， 目前支持internal-action|command|skill|shell。需要与下面的 command 配合使用
  其中 internal-action 支持 framework_generate（生成脚本框架，复用1.0场景）和 evaluation_code（代码评估，读取生成的脚本代码和Excel中对应的最终上库代码进行对比评估）。
  command 适用于自定义的Command指令（定义在.testagent\commands中）
  skill 适用于自定义skill技能（定义在.testagent\skills中）
  shell 适用于本地可执行指令
* command：具体执行的命令，需要与上面的 type 配合使用
  当 type 为 internal-action 时，该属性值为 framework_generate 或 evaluation_code
  当 type 为 command 时，该属性值为.testagent\commands中定义的md文件名称
  当 type 为 skill 时，该属性值为.testagent\skills中定义的技能名称
  当 type 为 shell 时，该属性值为本地可执行的具体执行，可以是一个可执行的cmd指令，或者shell脚本，或者可执行的任意脚本。
* arguments：该阶段可传入的参数。插件会提供默认的用例相关的参数变量使用。详情见下面的 **参数变量说明**
* showOnMenu：true|false,该属性可选，为true时，在用例视图右键菜单中可显示出该阶段name，可单独触发执行

**参数变量说明**
插件本身提供了用例信息的系统变量可使用。具体如下

* $framework_script_path 框架脚本生成位置，标准场景下，会在.testagent\temp目录下生成一个临时文件用来存放框架脚本，所有接纳之前的修改都是基于该框架脚本内容进行的。接纳后会自动删除该临时文件。
* $target_path 用户确认的脚本保存路径，最终脚本生成的路径
* $test_case_name 用例名称
* $test_case_number 用例编号
* $test_step 用例步骤
* $pre_condition 前置条件
* $expected_result 预期结果
* $test_case_parent_path 用例所在的特性目录
* $tc_info_list 批量场景下勾选的所有用例信息
* $local_file_path 当前项目目录下已存在的该用例的文件路径
* $user_id 当前生成脚本的用户id
* $project_id 当前项目ID
* $version_uri 当前版本URI
* $iteration_uri 迭代URI
* $test_service_id cloudtest平台的serviceId
* $suite_path 测试套路径
* $exeplatform 执行平台

> **⚠️ 注意：**
> case_operation_menu,file_operation_menu 不支持$framework_script_path,$target_path变量

**打点用例编号提取 配置示例**

```json
{
  "case_number_extract_config": [{
    "language": "json",
    "expression": ""
  }]
}
```
**打点用例编号提取 配置说明**

* language：脚本使用的语言，如json/python/java
* expression: 自定义提取用例编号的正则表达式

**evaluation_code 配置示例**

evaluation_code 用于对生成的脚本代码与Excel中标准答案进行对比评估，建议配置在 `case_operation_menu` 中作为最后一个步骤：

```json
{
  "case_operation_menu": [
    {
      "name": "代码评估",
      "steps": [
        {
          "name" : "生成框架脚本",
          "type" : "internal-action",
          "command" : "framework_generate",
          "arguments" : ""
        },
        {
          "name" : "生成用例脚本",
          "type" : "command",
          "command" : "script_generate",
          "arguments" : "$framework_script_path $target_path"
        },
        {
          "name": "代码评估",
          "type": "internal-action",
          "command": "evaluation_code",
          "arguments": "$test_case_number $framework_script_path .testagent/input.xlsx"
        }
      ]
    }
  ]
}
```

**evaluation_code 说明**

* 建议配置在 case_operation_menu 中，作为最后一个步骤，此时脚本已经生成，可使用 `$framework_script_path` 获取脚本文件路径
* arguments 格式：`用例编号 脚本路径 Excel路径`，三个参数用空格分隔，Excel路径支持相对路径（基于项目根目录）
* Excel文件需包含"TC编号"和"最终上库的代码"两列，格式如下：

| TC编号 | 最终上库的代码 |
|--------|---------------|
| test_delete_phone_001 | D:\py\llm_training_base-master\test-delete-phone-001.py |
| test_delete_phone_002 | D:\py\llm_training_base-master\test-delete-phone-002.py |

  TC编号用于匹配当前用例，最终上库的代码为标准答案代码，填写绝对路径或者当前项目的相对路径（插件会自动读取路径值对应的文件内容）
* 目前支持 python 和 java 两种语言，根据脚本文件扩展名自动判断，其他语言会返回错误并结束流程
* 评估结果会保存到 `.testagent/evaluation/{时间戳}/evaluation_result.xlsx`，同一批次勾选的多个用例结果写入同一个Excel
* 批量场景下，每次流程的所有用例评估结果会追加到同一个时间戳目录下的Excel文件中

# MCP配置

## 插件市场地址

插件市场地址见：[AI Market SDK - WIKI](https://wiki.huawei.com/domains/59421/wiki/286914/WIKI202601059666406)

## 插件市场mcp配置

### 配置样例

1. 登录插件市场.浏览并选择所需的 MCP 插件。
2. 记录该插件的名称与版本号。
3. 将配置填写至对应的配置文件，配置格式如下所示。配置文件位置因版本而异，详见下文。

```
"mcp": {
    "dts-test-beta": {
        "version": "1.0.0"
    }
}
```

### 4.5.5版本及以前

项目级配置目录，当前项目生效： 当前项目的 .testagent\\kernel.jsonc
用户级配置目录，全局生效： C:\\Users\\用户\\工号\\.testagent\\kernel.jsonc

请注意，对应的插件市场配置里，不支持headers里存在 __X_AUTH_TOKEN__ 和 __COOKIE__ 的MCP。

### 4.5.6版本及以后

项目级配置目录，当前项目生效： 当前项目的 .testagent\\testagent.json
（**请注意文件名不一样了**）

同时，支持 headers中增加key和占位符，支持的字段有：
"Cookie":"__COOKIE__"
"X-USER-TOKEN": "__X_AUTH_TOKEN__"
"X-Auth-TOKEN": "__X_AUTH_TOKEN__"

另外，由于nga不支持headers，即插件市场上的配置里不能有

```
"headers": {
},
```

配置后在nga里无法使用。所以，如果您同时使用nga和testagent，可以这么规避：
1、同一个mcp 复制出一个新的mcp给testagent专用，名字修改为{MCP名称}-testagent。
2、使用不同的版本分别给 testagent 和 nga使用。

### Cli模式

Cli不支持直接通过插件市场配置。如果有需要，可以从插件市场上获取插件的配置信息，再通过自定义mcp的方式配置。自定义MCP不支持透传Token。
> **⚠️ 注意：**
linux x86_64架构，需要root权限，非root用户需要授权/var/tmp/musl-lib目录访问权限
## 自定义mcp配置

### 配置样例

```
{
  "mcp": {
    "MCP名字": {
      "type": "local",
      "timeout":30000,
      "command": ["python",
				"C:/Users/mysql_mcp_tool/mysql_server.py" //本地mcp路径],
      "environment" : {},
      "enabled": true
    }
  }
}
```

【字段说明】

type: 必填项，值必须为 "local"。

command: 必填项，启动 MCP 服务器的命令和参数（例如：["python","C:/Users/mysql_mcp_tool/mysql_server.py" ]）。

environment: 可选，设置环境变量。

enabled: 可选，默认为 false，设置为 true 以启用本地服务器。

timeout: 可选，默认为 5000 毫秒，请求超时时间。

### 4.5.6版本及以前

项目级配置目录，当前项目生效： 当前项目的 .testagent\\kernel.jsonc
用户级配置目录，全局生效： C:\\Users\\用户\\{工号}\\.testagent\\kernel.jsonc

### 4.5.7版本及以后

项目级配置目录，当前项目生效： 当前项目的 .opencode/mcp/mcp_settings.json
用户级配置目录，全局生效： C:/Users/用户/{工号}/.config/opencode/mcp/mcp_settings.json

### Cli模式

4.5.6版本及之后支持cli模式
项目级配置目录，当前项目生效： 当前项目的 .opencode/mcp/mcp_settings.json
用户级配置目录，全局生效： C:/Users/用户/{工号}/.config/opencode/mcp/mcp_settings.json

## 备注说明

1、使用MCP服务器时,它会占用上下文空间。如果您启用了大量工具，模型上下文消耗会迅速增加。因此，我们建议谨慎选择要使用的MCP服务器。

2、MCP建议项目级配置



