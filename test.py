from pydantic import BaseModel

class Student(BaseModel):
    name: str
    age: int
    course: str


student = Student(
    name = "Anurag",
    age=19,
    course = "BTech CSE"
)

print(student)
print(student.name)
