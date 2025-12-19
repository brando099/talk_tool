import oss2
from oss2.models import PartInfo

# ====== 你提供的 STS 信息 ======
REGION = "oss-cn-hongkong"
ACCESS_KEY_ID = "STS.NXevoqGzTVMHuXfqRurGB4j1e"
ACCESS_KEY_SECRET = "68Xr5bssrLSNU8BG5qTNVvMxgLcKRgxgZsEGBmRKQd4L"
SECURITY_TOKEN = "CAISxgJ1q6Ft5B2yfSjIr5vQPdXFqqV14Y+jd37XlVIgfshu26+ahzz2IHhMeXVpCegXtfwxnW9V5voelqFvUJNJAEvfdpOBfniJK1jzDbDasumZsJYm6vT8a0XxZjf/2MjNGZabKPrWZvaqbX3diyZ32sGUXD6+XlujQ/br4NwdGbZxZASjaidcD9p7PxZrrNRgVUHcLvGwKBXn8AGyZQhKwlcm2TIksP/gmpPBukuO3Q3Ap7VL99ShEP+NdNJxOZpzadCx0dFte7DJuCwqsEASqfsv3PQVom+Z547AUwUN+W6HNq/d88FmKAw8fKUhHLNep/WmhV/tCgAeLF6WIX9sSgI1O0y3LOjIqEA0SfAkyPOXXwJaKqa8Q8EOh7Gx/qqNLT4XOANIetMoIHN6CBwmQzjcLqNrUJhmyKrr5yAttMkimi3UkT2AlRqAAW/94wnU2U0PgW5sXFC4NqfbmYTH7B6iuMUsqc/CuQ7VE4jvZHnWmoPIpLd8ZHFj1vR0qMWK6+yd96CtrRJIPCacwYHSKEczxmkaJO3XGBwbtd7lvJuQGtVfKLhH8RZ4RA2EHBj3Fr0uMDejGq+/wLMU3Tre/cbSZyGSAd+97zY4IAA="

BUCKET_NAME = "im-aitalk-resource"
ENDPOINT = "https://oss-accelerate.aliyuncs.com"  # 你给的

def multipart_upload_one_part(local_file: str, object_key: str):
    auth = oss2.StsAuth(ACCESS_KEY_ID, ACCESS_KEY_SECRET, SECURITY_TOKEN)
    bucket = oss2.Bucket(auth, ENDPOINT, BUCKET_NAME)

    # 1) InitMultipartUpload  ==> 对应 ?uploads
    init = bucket.init_multipart_upload(
        object_key,
        headers={"Content-Type": "image/png"}
    )
    upload_id = init.upload_id
    print("uploadId =", upload_id)

    # 2) UploadPart(partNumber=1)  ==> 对应 ?partNumber=1&uploadId=...
    with open(local_file, "rb") as f:
        data = f.read()

    up = bucket.upload_part(
        key=object_key,
        upload_id=upload_id,
        part_number=1,
        data=data
    )
    etag = up.etag
    print("part etag =", etag)

    # 3) CompleteMultipartUpload  ==> 对应 ?uploadId=... + XML
    parts = [PartInfo(1, etag)]
    bucket.complete_multipart_upload(object_key, upload_id, parts)
    print("complete ok")

    return upload_id, etag




if __name__ == "__main__":
    # 示例
    # chat/2/b6e2232835024a3bbf97742d44ee1f97/e32bbc169e2a0f2e5e7b19a3ce16d264.jpg?partNumber=1&uploadId=91C0BBB2BE4B48F9A3171DC5BF5A0CED
    local_png = "/Users/lenmon/Downloads/Midjourney图片/Snipaste_2024-11-22_23-34-09.png"
    oss_key = "chat/2/b6e2232835024a3bbf97742d44ee1f97/e32bbc169e2a0f2e5e7b19a3ce16d270.png"
    # https://refer.uutalk.vip/chat/2/b6e2232835024a3bbf97742d44ee1f97/e32bbc169e2a0f2e5e7b19a3ce16d270.png
    multipart_upload_one_part(local_png, oss_key)