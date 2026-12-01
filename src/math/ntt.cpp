#pragma once
#include <bits/stdc++.h>
using namespace std;

using ll = long long;

/**
 * 快速数论变换 (NTT - 模数 998244353, 原根 G = 3)
 * 复杂度: mult O(N log N), poly_pow O(L log L log k), poly_prod O(N log^2 N)
 */
struct NTT {
    const int MOD = 998244353;
    const int G = 3;

    // 功能: 快速幂 a^b % MOD
    // 传参: a 底数, b 指数
    ll ksm(ll a, ll b) const {
        ll res = 1;
        a = (a % MOD + MOD) % MOD;
        for (; b > 0; b >>= 1, a = a * a % MOD) {
            if (b & 1) res = res * a % MOD;
        }
        return res;
    }

    // 功能: 费马小定理求逆元
    // 传参: a 待求逆元的整数
    ll inv(ll a) const {
        return ksm(a, MOD - 2);
    }

    // 功能: NTT / INTT 核心变换 (系数 <-> 点值)
    // 传参: a 系数数组 (长度需为 2^k), inv_flag false: 正变换 / true: 逆变换
    void transf(vector<int>& a, bool inv_flag) const {
        int n = a.size();
        if (n <= 1) return;

        vector<int> rev(n, 0);
        int bit = __builtin_ctz(n);
        for (int i = 0; i < n; ++i) {
            rev[i] = (rev[i >> 1] >> 1) | ((i & 1) << (bit - 1));
            if (i < rev[i]) swap(a[i], a[rev[i]]);
        }

        for (int len = 2; len <= n; len <<= 1) {
            ll wlen = ksm(G, (MOD - 1) / len);
            if (inv_flag) wlen = inv(wlen);
            int half = len >> 1;

            for (int i = 0; i < n; i += len) {
                ll w = 1;
                for (int j = 0; j < half; ++j) {
                    int u = a[i + j];
                    int v = 1LL * a[i + j + half] * w % MOD;
                    a[i + j] = (u + v >= MOD ? u + v - MOD : u + v);
                    a[i + j + half] = (u - v < 0 ? u - v + MOD : u - v);
                    w = w * wlen % MOD;
                }
            }
        }

        if (inv_flag) {
            ll inv_n = inv(n);
            for (int i = 0; i < n; ++i) {
                a[i] = 1LL * a[i] * inv_n % MOD;
            }
        }
    }

    // 功能: 多项式乘法 (卷积) C(x) = A(x) * B(x)
    // 传参: a, b 多项式系数向量 (下标 i 为 x^i 项系数)
    // 返回: 卷积后的系数向量 (size = deg(A) + deg(B) + 1)
    vector<int> mult(vector<int> a, vector<int> b) const {
        if (a.empty() || b.empty()) return {};
        int sz = a.size() + b.size() - 1;
        int n = 1;
        while (n < sz) n <<= 1;

        a.resize(n, 0);
        b.resize(n, 0);
        transf(a, false);
        transf(b, false);
        for (int i = 0; i < n; ++i) {
            a[i] = 1LL * a[i] * b[i] % MOD;
        }
        transf(a, true);

        a.resize(sz);
        return a;
    }

    // 功能: 多项式快速幂 A^k(x)
    // 传参: a 底数多项式系数, k 幂次, lim 最高次数限制 (截断保留到 <= lim 次项, 默认 -1 不截断)
    // 返回: 结果多项式系数向量
    vector<int> poly_pow(vector<int> a, ll k, int lim = -1) const {
        vector<int> res = {1};
        if (lim != -1 && (int)a.size() > lim + 1) a.resize(lim + 1);
        while (k > 0) {
            if (k & 1) {
                res = mult(res, a);
                if (lim != -1 && (int)res.size() > lim + 1) res.resize(lim + 1);
            }
            if (k > 1) {
                a = mult(a, a);
                if (lim != -1 && (int)a.size() > lim + 1) a.resize(lim + 1);
            }
            k >>= 1;
        }
        return res;
    }

    // 功能: 分治 NTT 求 n 个多项式连乘 F_1(x) * ... * F_n(x)
    // 传参: polys 待连乘的多项式集合, lim 最高次数限制 (默认 -1 不截断)
    // 返回: 连乘结果多项式系数向量
    vector<int> poly_prod(const vector<vector<int>>& polys, int lim = -1) const {
        if (polys.empty()) return {1};

        auto dfs = [&](auto&& self, int l, int r) -> vector<int> {
            if (l == r) {
                auto res = polys[l];
                if (lim != -1 && (int)res.size() > lim + 1) res.resize(lim + 1);
                return res;
            }
            int mid = l + (r - l) / 2;
            auto res = mult(self(self, l, mid), self(self, mid + 1, r));
            if (lim != -1 && (int)res.size() > lim + 1) res.resize(lim + 1);
            return res;
        };

        return dfs(dfs, 0, (int)polys.size() - 1);
    }
};

/*
使用示范 (约定: 下标 i 对应 x^i 项系数，即 {a0, a1, a2} 表示 a0 + a1*x + a2*x^2):
    NTT ntt;

    // 1. 多项式乘法: (1 + 2x) * (3 + 4x) = 3 + 10x + 8x^2
    vector<int> c = ntt.mult({1, 2}, {3, 4}); // c == {3, 10, 8}

    // 2. 多项式快速幂: (1 + x)^3 = 1 + 3x + 3x^2 + x^3
    //    第 3 个参数 lim = 2 表示只保留 <= 2 次的项 (向量长度为 3); 不传则默认保留全部项
    vector<int> p = ntt.poly_pow({1, 1}, 3, 2); // p == {1, 3, 3}

    // 3. 多项式分治连乘: (1 + x) * (1 + 2x) * (1 + 3x) = 1 + 6x + 11x^2 + 6x^3
    vector<vector<int>> polys = {{1, 1}, {1, 2}, {1, 3}};
    vector<int> prod = ntt.poly_prod(polys);    // prod == {1, 6, 11, 6} (若只需前 K 项可传 lim = K)
*/
