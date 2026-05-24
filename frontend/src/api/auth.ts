import apiClient from "./client";
import type { Token, User } from "../types";

export async function registerUser(
  email: string,
  password: string
): Promise<User> {
  const resp = await apiClient.post<User>("/auth/register", {
    email,
    password,
  });
  return resp.data;
}

export async function loginUser(
  email: string,
  password: string
): Promise<string> {
  const resp = await apiClient.post<Token>("/auth/login", { email, password });
  const token = resp.data.access_token;
  localStorage.setItem("token", token);
  return token;
}

export async function getMe(): Promise<User> {
  const resp = await apiClient.get<User>("/auth/me");
  return resp.data;
}

export function logout(): void {
  localStorage.removeItem("token");
}
