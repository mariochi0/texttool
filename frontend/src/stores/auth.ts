import { defineStore } from "pinia";
import { computed, ref } from "vue";

import http from "@/api/http";

export interface AuthUser {
  id: string;
  username: string;
  display_name: string;
  email?: string | null;
  is_admin: boolean;
}

interface LoginPayload {
  access_token: string;
  token_type: string;
  expires_in: number;
  user: AuthUser;
}

interface ApiResponse<T> {
  code: string;
  message: string;
  data: T;
}

const TOKEN_KEY = "access_token";
const USER_KEY = "auth_user";

function readStoredUser(): AuthUser | null {
  const raw = localStorage.getItem(USER_KEY);
  if (!raw) {
    return null;
  }
  try {
    return JSON.parse(raw) as AuthUser;
  } catch {
    return null;
  }
}

export const useAuthStore = defineStore("auth", () => {
  const token = ref(localStorage.getItem(TOKEN_KEY) ?? "");
  const user = ref<AuthUser | null>(readStoredUser());
  const isAuthenticated = computed(() => Boolean(token.value));

  async function login(username: string, password: string): Promise<void> {
    const response = await http.post<ApiResponse<LoginPayload>>("/auth/login", {
      username,
      password,
    });
    const payload = response.data.data;
    token.value = payload.access_token;
    user.value = payload.user;
    localStorage.setItem(TOKEN_KEY, payload.access_token);
    localStorage.setItem(USER_KEY, JSON.stringify(payload.user));
  }

  function logout(): void {
    token.value = "";
    user.value = null;
    localStorage.removeItem(TOKEN_KEY);
    localStorage.removeItem(USER_KEY);
  }

  return { token, user, isAuthenticated, login, logout };
});
