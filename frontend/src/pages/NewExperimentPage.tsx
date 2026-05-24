import { useState } from "react";
import {
  Alert,
  Button,
  Card,
  Form,
  Input,
  InputNumber,
  message,
  Modal,
  Radio,
  Select,
  Steps,
  Table,
  Tabs,
  Typography,
  Upload,
} from "antd";
import { InboxOutlined } from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import {
  createManualExperiment,
  detectColumns,
  uploadCSV,
} from "../api/experiments";
import type { ColumnSuggestions } from "../types";

const { Dragger } = Upload;

// ─── CSV Tab ─────────────────────────────────────────────────

function CsvUploadTab() {
  const navigate = useNavigate();
  const [step, setStep] = useState(0);
  const [file, setFile] = useState<File | null>(null);
  const [suggestions, setSuggestions] = useState<ColumnSuggestions | null>(null);
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();

  const uploadExperiment = async (
    values: {
      name: string;
      description?: string;
      metric_name: string;
      group_column: string;
      control_label?: string;
      treatment_label?: string;
    },
    removeNulls = false
  ) => {
    if (!file) return;
    setLoading(true);
    try {
      await uploadCSV(file, { ...values, remove_nulls: removeNulls });
      message.success("Эксперимент создан!");
      navigate("/dashboard");
    } catch (error) {
      const detail =
        (error as any)?.response?.data?.detail ||
        "Ошибка при создании эксперимента";
      message.error(detail);
    } finally {
      setLoading(false);
    }
  };

  const handleFileSelect = async (f: File) => {
    setFile(f);
    setLoading(true);
    try {
      const result = await detectColumns(f);
      setSuggestions(result);
      form.setFieldsValue({
        group_column: result.suggested_group,
        metric_name: result.suggested_metric,
      });
      setStep(1);
    } catch (err) {
      message.error("Не удалось прочитать файл. Проверьте формат CSV.");
    } finally {
      setLoading(false);
    }
  };

  const handleSubmit = async (values: {
    name: string;
    description?: string;
    metric_name: string;
    group_column: string;
  }) => {
    if (!file || !suggestions) return;

    const groupNulls =
      suggestions.column_null_counts[values.group_column] ?? 0;
    const metricNulls =
      suggestions.column_null_counts[values.metric_name] ?? 0;
    const totalNullRows = suggestions.rows_with_nulls;
    const hasSelectedNulls = groupNulls > 0 || metricNulls > 0;

    if (totalNullRows > 0) {
      Modal.confirm({
        title: hasSelectedNulls
          ? "Пустые значения в ключевых столбцах"
          : "Найдены пустые значения",
        content: (
          <div>
            <p>
              В файле найдено {totalNullRows} строк с пустыми значениями.
            </p>
            {hasSelectedNulls ? (
              <p>
                В выбранных столбцах группы или метрики есть пустые значения.
                Такие строки необходимо удалить, иначе загрузка не будет выполнена.
              </p>
            ) : (
              <p>
                Вы можете удалить строки с пустыми значениями перед загрузкой,
                чтобы очистить данные.
              </p>
            )}
          </div>
        ),
        okText: "Удалить и загрузить",
        cancelText: hasSelectedNulls
          ? "Отменить"
          : "Загрузить без удаления",
        onOk: () => uploadExperiment(values, true),
        onCancel: () => {
          if (hasSelectedNulls) {
            message.error(
              "Загрузка отменена. Удалите пустые значения и попробуйте снова."
            );
          } else {
            uploadExperiment(values, false);
          }
        },
      });
      return;
    }

    await uploadExperiment(values, false);
  };

  return (
    <div>
      <Steps
        current={step}
        items={[
          { title: "Загрузка файла" },
          { title: "Настройка колонок" },
        ]}
        style={{ marginBottom: 24 }}
      />

      {step === 0 && (
        <Dragger
          accept=".csv"
          showUploadList={false}
          beforeUpload={(f) => {
            handleFileSelect(f);
            return false;
          }}
        >
          <p className="ant-upload-drag-icon">
            <InboxOutlined />
          </p>
          <p className="ant-upload-text">
            Нажмите или перетащите CSV-файл
          </p>
          <p className="ant-upload-hint">
            Файл должен содержать колонку с группой (control/treatment) и
            колонку с числовой метрикой
          </p>
        </Dragger>
      )}

      {step === 1 && suggestions && (
        <>
          {suggestions.rows_with_nulls > 0 && (
            <Alert
              message="В файле найдены пустые значения"
              description={`Всего ${suggestions.rows_with_nulls} строк содержат хотя бы одно пустое значение. Вы сможете удалить их при загрузке.`}
              type="warning"
              showIcon
              style={{ marginBottom: 16 }}
            />
          )}
          <Form form={form} layout="vertical" onFinish={handleSubmit}>
          <Form.Item
            name="name"
            label="Название эксперимента"
            rules={[{ required: true, message: "Введите название" }]}
          >
            <Input placeholder="Например: Тест кнопки оформления заказа" />
          </Form.Item>

          <Form.Item name="description" label="Описание">
            <Input.TextArea placeholder="Краткое описание эксперимента (необязательно)" />
          </Form.Item>

          <Form.Item
            name="group_column"
            label="Колонка группы"
            rules={[{ required: true, message: "Выберите колонку" }]}
            tooltip="Колонка, определяющая к какой группе относится пользователь (control/treatment)"
            help={
              suggestions.suggested_group
                ? `Рекомендация: «${suggestions.suggested_group}» (обнаружено 2 уникальных значения)`
                : undefined
            }
          >
            <Select>
              {suggestions.columns.map((col) => (
                <Select.Option key={col} value={col}>
                  {col}
                  {col === suggestions.suggested_group
                    ? " (рекомендуется)"
                    : ""}
                </Select.Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item
            name="metric_name"
            label="Колонка метрики"
            rules={[{ required: true, message: "Выберите колонку" }]}
            tooltip="Числовая колонка с результатом (конверсия, выручка, время и т.д.)"
            help={
              suggestions.recommended_metrics.length > 0
                ? `Рекомендуемые колонки: ${suggestions.recommended_metrics.map(m => `«${m}»`).join(", ")}`
                : undefined
            }
          >
            <Select>
              {suggestions.columns.map((col) => (
                <Select.Option key={col} value={col}>
                  {col}
                  {suggestions.recommended_metrics.includes(col)
                    ? " (рекомендуется)"
                    : ""}
                  {suggestions.numeric_columns.includes(col)
                    ? ""
                    : " — не числовая"}
                </Select.Option>
              ))}
            </Select>
          </Form.Item>

          <Form.Item>
            <Button onClick={() => setStep(0)} style={{ marginRight: 8 }}>
              Назад
            </Button>
            <Button type="primary" htmlType="submit" loading={loading}>
              Создать эксперимент
            </Button>
          </Form.Item>
        </Form>
        </>
      )}
    </div>
  );
}

// ─── Manual Input Tab ────────────────────────────────────────

function ManualInputTab() {
  const navigate = useNavigate();
  const [metricType, setMetricType] = useState<"proportion" | "continuous">(
    "proportion"
  );
  const [loading, setLoading] = useState(false);
  const [form] = Form.useForm();

  const handleSubmit = async (values: Record<string, unknown>) => {
    setLoading(true);
    try {
      const payload: Parameters<typeof createManualExperiment>[0] = {
        name: values.name as string,
        description: (values.description as string) || "",
        metric_type: metricType,
      };

      if (metricType === "proportion") {
        payload.proportions = {
          control_size: values.control_size as number,
          control_conversions: values.control_conversions as number,
          treatment_size: values.treatment_size as number,
          treatment_conversions: values.treatment_conversions as number,
        };
      } else {
        payload.continuous = {
          control_size: values.control_size as number,
          control_mean: values.control_mean as number,
          control_std: values.control_std as number,
          treatment_size: values.treatment_size as number,
          treatment_mean: values.treatment_mean as number,
          treatment_std: values.treatment_std as number,
        };
      }

      await createManualExperiment(payload);
      message.success("Эксперимент создан!");
      navigate("/dashboard");
    } catch {
      message.error("Ошибка при создании эксперимента");
    } finally {
      setLoading(false);
    }
  };

  return (
    <Form form={form} layout="vertical" onFinish={handleSubmit}>
      <Form.Item
        name="name"
        label="Название эксперимента"
        rules={[{ required: true, message: "Введите название" }]}
      >
        <Input placeholder="Например: A/B тест конверсии лендинга" />
      </Form.Item>

      <Form.Item name="description" label="Описание">
        <Input.TextArea placeholder="Краткое описание (необязательно)" />
      </Form.Item>

      <Form.Item label="Тип метрики">
        <Radio.Group
          value={metricType}
          onChange={(e) => setMetricType(e.target.value)}
        >
          <Radio.Button value="proportion">
            Пропорция (конверсия)
          </Radio.Button>
          <Radio.Button value="continuous">
            Непрерывная (выручка, время)
          </Radio.Button>
        </Radio.Group>
      </Form.Item>

      <Typography.Title level={5}>Контрольная группа</Typography.Title>

      <Form.Item
        name="control_size"
        label="Количество пользователей"
        rules={[{ required: true, message: "Обязательное поле" }]}
      >
        <InputNumber min={1} style={{ width: "100%" }} />
      </Form.Item>

      {metricType === "proportion" ? (
        <Form.Item
          name="control_conversions"
          label="Количество конверсий"
          rules={[{ required: true, message: "Обязательное поле" }]}
        >
          <InputNumber min={0} style={{ width: "100%" }} />
        </Form.Item>
      ) : (
        <>
          <Form.Item
            name="control_mean"
            label="Среднее значение"
            rules={[{ required: true, message: "Обязательное поле" }]}
          >
            <InputNumber style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item
            name="control_std"
            label="Стандартное отклонение"
            rules={[{ required: true, message: "Обязательное поле" }]}
          >
            <InputNumber min={0} style={{ width: "100%" }} />
          </Form.Item>
        </>
      )}

      <Typography.Title level={5}>Тестовая группа</Typography.Title>

      <Form.Item
        name="treatment_size"
        label="Количество пользователей"
        rules={[{ required: true, message: "Обязательное поле" }]}
      >
        <InputNumber min={1} style={{ width: "100%" }} />
      </Form.Item>

      {metricType === "proportion" ? (
        <Form.Item
          name="treatment_conversions"
          label="Количество конверсий"
          rules={[{ required: true, message: "Обязательное поле" }]}
        >
          <InputNumber min={0} style={{ width: "100%" }} />
        </Form.Item>
      ) : (
        <>
          <Form.Item
            name="treatment_mean"
            label="Среднее значение"
            rules={[{ required: true, message: "Обязательное поле" }]}
          >
            <InputNumber style={{ width: "100%" }} />
          </Form.Item>
          <Form.Item
            name="treatment_std"
            label="Стандартное отклонение"
            rules={[{ required: true, message: "Обязательное поле" }]}
          >
            <InputNumber min={0} style={{ width: "100%" }} />
          </Form.Item>
        </>
      )}

      <Form.Item>
        <Button type="primary" htmlType="submit" loading={loading}>
          Создать эксперимент
        </Button>
      </Form.Item>
    </Form>
  );
}

// ─── Main Page ───────────────────────────────────────────────

export default function NewExperimentPage() {
  return (
    <div style={{ maxWidth: 700, margin: "0 auto" }}>
      <Typography.Title level={2}>Новый эксперимент</Typography.Title>

      <Card>
        <Tabs
          items={[
            {
              key: "csv",
              label: "Загрузить CSV",
              children: <CsvUploadTab />,
            },
            {
              key: "manual",
              label: "Ввести данные",
              children: <ManualInputTab />,
            },
          ]}
        />
      </Card>
    </div>
  );
}
