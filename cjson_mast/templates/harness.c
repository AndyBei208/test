#include <stdio.h>
#include <stdlib.h>
#include <string.h>
#include "cJSON.h"

// 读取文件内容
char* read_file(const char* path) {
    FILE* f = fopen(path, "rb");
    if (!f) return NULL;

    fseek(f, 0, SEEK_END);
    long size = ftell(f);
    fseek(f, 0, SEEK_SET);

    char* buf = malloc(size + 1);
    fread(buf, 1, size, f);
    buf[size] = '\0';
    fclose(f);
    return buf;
}

// Round-trip验证模式
int mode_roundtrip(const char* input) {
    cJSON* root1 = cJSON_Parse(input);
    if (!root1) {
        printf("{\"error\":\"parse_failed\"}\n");
        return 1;
    }

    char* printed = cJSON_Print(root1);
    if (!printed) {
        cJSON_Delete(root1);
        printf("{\"error\":\"print_failed\"}\n");
        return 1;
    }

    cJSON* root2 = cJSON_Parse(printed);
    if (!root2) {
        free(printed);
        cJSON_Delete(root1);
        printf("{\"error\":\"reparse_failed\"}\n");
        return 1;
    }

    // 输出两次解析的结果供Python端对比
    char* tree1 = cJSON_Print(root1);
    char* tree2 = cJSON_Print(root2);

    printf("{\"first_parse\":%s, \"second_parse\":%s, \"print_output\":%s}\n",
           tree1, tree2, printed);

    free(tree1);
    free(tree2);
    free(printed);
    cJSON_Delete(root1);
    cJSON_Delete(root2);

    return 0;
}

// 普通执行模式
int mode_execute(const char* input) {
    cJSON* root = cJSON_Parse(input);
    if (!root) {
        printf("PARSE_FAILED\n");
        return 1;
    }

    char* printed = cJSON_Print(root);
    if (printed) {
        printf("PRINT_OK: %s\n", printed);
        free(printed);
    }

    cJSON_Delete(root);
    printf("SUCCESS\n");
    return 0;
}

int main(int argc, char** argv) {
    if (argc < 3) {
        fprintf(stderr, "Usage: %s [--roundtrip|--execute] <input_file>\n", argv[0]);
        return 1;
    }

    const char* mode = argv[1];
    const char* input_file = argv[2];

    char* input = read_file(input_file);
    if (!input) {
        fprintf(stderr, "Failed to read input file\n");
        return 1;
    }

    int result;
    if (strcmp(mode, "--roundtrip") == 0) {
        result = mode_roundtrip(input);
    } else if (strcmp(mode, "--execute") == 0) {
        result = mode_execute(input);
    } else {
        fprintf(stderr, "Unknown mode: %s\n", mode);
        result = 1;
    }

    free(input);
    return result;
}
