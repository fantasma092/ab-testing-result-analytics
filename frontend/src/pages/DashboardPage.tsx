import { useEffect, useState } from "react";
import {
  Button,
  Card,
  Empty,
  List,
  message,
  Popconfirm,
  Tag,
  Typography,
} from "antd";
import {
  DeleteOutlined,
  ExperimentOutlined,
  FileTextOutlined,
  FormOutlined,
  PlusOutlined,
} from "@ant-design/icons";
import { useNavigate } from "react-router-dom";
import { deleteExperiment, listExperiments } from "../api/experiments";
import type { ExperimentListItem } from "../types";

export default function DashboardPage() {
  const navigate = useNavigate();
  const [experiments, setExperiments] = useState<ExperimentListItem[]>([]);
  const [loading, setLoading] = useState(true);

  const fetchExperiments = async () => {
    try {
      const data = await listExperiments();
      setExperiments(data);
    } catch {
      message.error("Не удалось загрузить эксперименты");
    } finally {
      setLoading(false);
    }
  };

  useEffect(() => {
    fetchExperiments();
  }, []);

  const handleDelete = async (id: number) => {
    try {
      await deleteExperiment(id);
      message.success("Эксперимент удалён");
      setExperiments((prev) => prev.filter((e) => e.id !== id));
    } catch {
      message.error("Ошибка при удалении");
    }
  };

  return (
    <div>
      <div
        style={{
          display: "flex",
          justifyContent: "space-between",
          alignItems: "center",
          marginBottom: 24,
        }}
      >
        <Typography.Title level={2} style={{ margin: 0 }}>
          Мои эксперименты
        </Typography.Title>
        <Button
          type="primary"
          icon={<PlusOutlined />}
          size="large"
          onClick={() => navigate("/experiments/new")}
        >
          Новый эксперимент
        </Button>
      </div>

      {!loading && experiments.length === 0 ? (
        <Card>
          <Empty
            image={
              <ExperimentOutlined style={{ fontSize: 64, color: "#bbb" }} />
            }
            description="У вас пока нет экспериментов"
          >
            <Button
              type="primary"
              onClick={() => navigate("/experiments/new")}
            >
              Создать первый эксперимент
            </Button>
          </Empty>
        </Card>
      ) : (
        <List
          loading={loading}
          grid={{ gutter: 16, xs: 1, sm: 1, md: 2, lg: 3 }}
          dataSource={experiments}
          renderItem={(exp) => (
            <List.Item>
              <Card
                hoverable
                onClick={() => navigate(`/experiments/${exp.id}`)}
                actions={[
                  <Popconfirm
                    key="delete"
                    title="Удалить эксперимент?"
                    onConfirm={(e) => {
                      e?.stopPropagation();
                      handleDelete(exp.id);
                    }}
                    onCancel={(e) => e?.stopPropagation()}
                  >
                    <DeleteOutlined
                      onClick={(e) => e.stopPropagation()}
                      style={{ color: "#ff4d4f" }}
                    />
                  </Popconfirm>,
                ]}
              >
                <Card.Meta
                  title={exp.name}
                  description={
                    <div>
                      <div style={{ marginBottom: 8 }}>
                        <Tag
                          icon={
                            exp.input_mode === "csv" ? (
                              <FileTextOutlined />
                            ) : (
                              <FormOutlined />
                            )
                          }
                          color={
                            exp.input_mode === "csv" ? "blue" : "green"
                          }
                        >
                          {exp.input_mode === "csv"
                            ? "CSV"
                            : "Ручной ввод"}
                        </Tag>
                      </div>
                      {exp.metric_name && (
                        <Typography.Text type="secondary">
                          Метрика: {exp.metric_name}
                        </Typography.Text>
                      )}
                      <br />
                      <Typography.Text type="secondary" style={{ fontSize: 12 }}>
                        {new Date(exp.created_at).toLocaleDateString("ru-RU")}
                      </Typography.Text>
                    </div>
                  }
                />
              </Card>
            </List.Item>
          )}
        />
      )}
    </div>
  );
}
